"""Inventory tests: stock in/out, transfers, valuation, low stock and labels."""

from datetime import date, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Role, User
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError, InsufficientStockError
from apps.inventory import imports, services
from apps.inventory.models import Product, ProductCategory, StockItem, StockMove, StockTransfer
from apps.inventory.tasks import check_low_stock
from apps.notifications.models import Notification
from apps.warehouse.models import Warehouse


class InventoryTests(TestCase):
    """Stock service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Stock Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.other = Warehouse.all_objects.create(company=self.company, name="Annex", code="WH-002")
        self.product = Product.all_objects.create(company=self.company, sku="SKU-1", name="Bolt", cost_price=Decimal("2.50"), sale_price=Decimal("5.00"), reorder_level=Decimal("5"))

    def test_receive_and_issue(self):
        services.receive_stock(self.product, self.warehouse, 20, Decimal("2.50"), reference="GRN-1")
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("20.00"))
        services.issue_stock(self.product, self.warehouse, 8, reference="INV-1")
        self.assertEqual(services.stock_on_hand(self.product), Decimal("12.00"))
        self.assertEqual(self.product.moves.count(), 2)

    def test_insufficient_stock_raises(self):
        services.receive_stock(self.product, self.warehouse, 3)
        with self.assertRaises(InsufficientStockError):
            services.issue_stock(self.product, self.warehouse, 5)
        self.assertEqual(services.stock_on_hand(self.product), Decimal("3.00"))

    def test_fefo_batch_issue(self):
        self.product.track_batches = True
        self.product.save()
        services.receive_stock(self.product, self.warehouse, 5, batch_number="B-LATE", expiry_date=date.today() + timedelta(days=60))
        services.receive_stock(self.product, self.warehouse, 5, batch_number="B-SOON", expiry_date=date.today() + timedelta(days=10))
        services.issue_stock(self.product, self.warehouse, 6)
        remaining = dict(StockItem.all_objects.filter(product=self.product).values_list("batch_number", "quantity"))
        self.assertEqual(remaining, {"B-LATE": Decimal("4.00")})

    def test_transfer_between_warehouses(self):
        services.receive_stock(self.product, self.warehouse, 10)
        transfer = StockTransfer.all_objects.create(company=self.company, product=self.product, from_warehouse=self.warehouse, to_warehouse=self.other, quantity=4)
        services.complete_stock_transfer(transfer)
        transfer.refresh_from_db()
        self.assertEqual(transfer.status, "completed")
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("6.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.other), Decimal("4.00"))
        with self.assertRaises(BusinessRuleError):
            services.complete_stock_transfer(transfer)

    def test_same_warehouse_transfer_rejected(self):
        with self.assertRaises(BusinessRuleError):
            services.transfer_stock(self.product, self.warehouse, self.warehouse, 1)

    def test_valuation_and_low_stock(self):
        services.receive_stock(self.product, self.warehouse, 4, Decimal("2.50"))
        valuation = services.stock_valuation(self.company)
        self.assertEqual(valuation["total_value"], Decimal("10.00"))
        low = services.low_stock_items(self.company)
        self.assertEqual(len(low), 1)
        self.assertEqual(low[0]["sku"], "SKU-1")

    def test_label_pdf(self):
        pdf = services.product_label_pdf(self.product, 2)
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_barcode_generated(self):
        self.assertEqual(self.product.barcode, "BC-SKU-1")

    def test_set_stock_level_adds_reduces_and_logs_adjustment(self):
        move = services.set_stock_level(self.product, self.warehouse, 10, unit_cost=Decimal("3.00"), reference="CSV-IMPORT")
        self.assertEqual(move.move_type, "adjustment")
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("10.00"))
        self.assertEqual(StockItem.all_objects.get(product=self.product).unit_cost, Decimal("3.00"))
        move = services.set_stock_level(self.product, self.warehouse, 4, reference="CSV-IMPORT")
        self.assertEqual(move.quantity, Decimal("6.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("4.00"))
        self.assertIsNone(services.set_stock_level(self.product, self.warehouse, 4))
        services.set_stock_level(self.product, self.warehouse, 0)
        self.assertEqual(StockItem.all_objects.filter(product=self.product).count(), 0)
        self.assertEqual(StockMove.all_objects.filter(product=self.product, move_type="adjustment").count(), 3)
        with self.assertRaises(BusinessRuleError):
            services.set_stock_level(self.product, self.warehouse, -1)


class InventoryCsvImportTests(TestCase):
    """CSV import for products and stock levels: row checks and saving."""

    def setUp(self):
        self.company = Company.objects.create(name="Import Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.other = Warehouse.all_objects.create(company=self.company, name="Annex", code="WH-002")
        self.product = Product.all_objects.create(company=self.company, sku="BOLT", name="Bolt", cost_price=Decimal("2.50"), sale_price=Decimal("5.00"))
        self.batched = Product.all_objects.create(company=self.company, sku="MED", name="Medicine", track_batches=True)
        self.user = User.objects.create_user(email="stock@import.test", password="Str0ngPass!234", company=self.company, is_staff=True)

    def _upload(self, text, filename="import.csv"):
        return SimpleUploadedFile(filename, text.encode("utf-8"), content_type="text/csv")

    def test_product_preview_flags_row_errors_without_saving(self):
        text = (
            "sku,name,category,unit,type,cost_price,sale_price,tax_rate,reorder_level,active\n"
            "NEW-1,New Widget,Gadgets,pcs,goods,4.50,9.99,10,20,yes\n"
            "NEW-2,,Gadgets,pcs,goods,4.50,9.99,10,20,yes\n"
            "NEW-3,Bad Price,Gadgets,pcs,goods,4.50,abc,10,20,yes\n"
            "NEW-1,Repeat,Gadgets,pcs,goods,1,2,0,0,no\n"
            "NEW-4,Bad Type,Gadgets,pcs,bogus,1,2,0,0,maybe\n"
        )
        result = imports.validate_products(self.company, text)
        self.assertFalse(result["can_import"])
        self.assertEqual(result["error_count"], 4)
        rows = result["rows"]
        self.assertEqual(rows[0]["action"], "create")
        self.assertIn("Name is required for a new product.", rows[1]["errors"])
        self.assertIn("Sale price must be a number.", rows[2]["errors"])
        self.assertIn("SKU NEW-1 is already used on line 2.", rows[3]["errors"])
        self.assertIn("Type must be goods or service.", rows[4]["errors"])
        self.assertIn("Active must be yes or no.", rows[4]["errors"])
        self.assertEqual(Product.all_objects.filter(company=self.company, sku="NEW-1").count(), 0)
        with self.assertRaises(imports.ImportErrors):
            imports.apply_products(self.company, self.user, text)
        self.assertEqual(Product.all_objects.filter(company=self.company, sku="NEW-1").count(), 0)

    def test_product_import_creates_and_updates(self):
        text = (
            "\ufeffSKU;Name;Category;Unit;Type;Cost price;Sale price;Tax rate;Reorder level;Active\n"
            "NEW-1;New Widget;Gadgets;pcs;goods;4.50;9.99;10;20;yes\n"
            "BOLT;;;box;;;;;;no\n"
        )
        result = imports.validate_products(self.company, text)
        self.assertTrue(result["can_import"], result["rows"])
        self.assertEqual([row["action"] for row in result["rows"]], ["create", "update"])
        self.assertIn("New category: Gadgets.", result["rows"][0]["detail"])
        summary = imports.apply_products(self.company, self.user, text)
        self.assertEqual(summary, {"created": 1, "updated": 1, "rows": 2})
        new = Product.all_objects.get(company=self.company, sku="NEW-1")
        self.assertEqual(new.name, "New Widget")
        self.assertEqual(new.category.name, "Gadgets")
        self.assertEqual(new.sale_price, Decimal("9.99"))
        self.assertEqual(new.reorder_level, Decimal("20.00"))
        self.assertTrue(new.barcode.startswith("BC-NEW-1"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.name, "Bolt")
        self.assertEqual(self.product.unit, "box")
        self.assertEqual(self.product.cost_price, Decimal("2.50"))
        self.assertFalse(self.product.is_active)

    def test_product_import_file_errors(self):
        with self.assertRaisesMessage(imports.ImportFileError, "Missing required column(s): Name."):
            imports.validate_products(self.company, "sku\nA\n")
        with self.assertRaisesMessage(imports.ImportFileError, "no data rows"):
            imports.validate_products(self.company, "sku,name\n")
        with self.assertRaisesMessage(imports.ImportFileError, "no rows"):
            imports.validate_products(self.company, "\n")
        with self.assertRaises(imports.ImportFileError):
            imports.decode_upload(SimpleUploadedFile("empty.csv", b"", content_type="text/csv"))
        with self.assertRaises(imports.ImportFileError):
            imports.decode_upload(SimpleUploadedFile("bad.csv", b"\xff\xfe", content_type="text/csv"))

    def test_stock_preview_and_apply(self):
        services.receive_stock(self.product, self.warehouse, 5)
        text = (
            "sku,warehouse,quantity,unit_cost,batch,expiry\n"
            "BOLT,WH-001,12,3.00,,2026-12-31\n"
            "BOLT,WH-002,4,,,\n"
            "MED,WH-001,3,,B-1,2027-01-31\n"
        )
        result = imports.validate_stock(self.company, text)
        self.assertTrue(result["can_import"], result["rows"])
        self.assertEqual([row["action"] for row in result["rows"]], ["add", "add", "add"])
        self.assertEqual(result["rows"][0]["action_label"], "Add 7.00")
        self.assertIn("On hand: 5.00.", result["rows"][0]["detail"])
        summary = imports.apply_stock(self.company, self.user, text)
        self.assertEqual(summary, {"added": 3, "reduced": 0, "unchanged": 0, "rows": 3})
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("12.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.other), Decimal("4.00"))
        self.assertEqual(services.stock_on_hand(self.batched, self.warehouse), Decimal("3.00"))
        item = StockItem.all_objects.get(product=self.product, warehouse=self.warehouse)
        self.assertEqual(item.unit_cost, Decimal("3.00"))
        self.assertEqual(item.expiry_date, date(2026, 12, 31))
        moves = StockMove.all_objects.filter(company=self.company, move_type="adjustment")
        self.assertEqual(moves.count(), 3)
        self.assertEqual(moves.filter(reference="CSV-IMPORT").count(), 3)
        second = imports.apply_stock(self.company, self.user, text)
        self.assertEqual(second, {"added": 0, "reduced": 0, "unchanged": 3, "rows": 3})
        reduced = imports.apply_stock(self.company, self.user, "sku,warehouse,quantity,unit_cost\nBOLT,WH-001,2,1.75\n")
        self.assertEqual(reduced, {"added": 0, "reduced": 1, "unchanged": 0, "rows": 1})
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("2.00"))
        item.refresh_from_db()
        self.assertEqual(item.unit_cost, Decimal("1.75"))

    def test_stock_preview_flags_row_errors(self):
        text = (
            "sku,warehouse,quantity,unit_cost,batch,expiry\n"
            "NOPE,WH-001,5,,,\n"
            "BOLT,WH-999,5,,,\n"
            "BOLT,WH-001,-1,,,\n"
            "BOLT,WH-001,5,x,,31-12-2026\n"
            "MED,WH-001,5,,,\n"
            "BOLT,WH-001,2,,\n"
            "BOLT,WH-001,3,,,\n"
        )
        result = imports.validate_stock(self.company, text)
        self.assertFalse(result["can_import"])
        rows = result["rows"]
        self.assertIn("No product has SKU NOPE.", rows[0]["errors"])
        self.assertIn("No warehouse has code or name WH-999.", rows[1]["errors"])
        self.assertIn("Quantity cannot be negative.", rows[2]["errors"])
        self.assertIn("Unit cost must be a number.", rows[3]["errors"])
        self.assertIn("Expiry must be a date in the form YYYY-MM-DD.", rows[3]["errors"])
        self.assertIn("Batch is required because this product tracks batches.", rows[4]["errors"])
        self.assertEqual(rows[5]["errors"], [])
        self.assertIn("is already used on line 7.", rows[6]["errors"][0])
        with self.assertRaises(imports.ImportErrors):
            imports.apply_stock(self.company, self.user, text)
        self.assertEqual(StockItem.all_objects.filter(company=self.company).count(), 0)

    def test_repeated_header_columns_are_rejected(self):
        with self.assertRaisesMessage(imports.ImportFileError, "Column SKU appears more than once in the header row."):
            imports.validate_products(self.company, "sku,name,SKU\nA-1,Alpha,A-1\n")
        with self.assertRaisesMessage(imports.ImportFileError, "Column Cost price appears more than once in the header row."):
            imports.validate_products(self.company, "sku,name,cost,cost_price\nA-1,Alpha,1,2\n")
        with self.assertRaisesMessage(imports.ImportFileError, "Column Warehouse code appears more than once in the header row."):
            imports.validate_stock(self.company, "sku,warehouse,quantity,warehouse_code\nBOLT,WH-001,1,WH-001\n")

    def test_confirm_step_rejects_oversized_text(self):
        self.client.force_login(self.user)
        text = "sku,name\nBIG-1," + "x" * imports.MAX_BYTES + "\n"
        response = self.client.post(reverse("inventory_products_import"), {"stage": "import", "csv_text": text})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The file is larger than 2 MB. Split it into smaller files.")
        self.assertEqual(Product.all_objects.filter(company=self.company, sku="BIG-1").count(), 0)

    def test_import_pages_show_preview_then_save(self):
        self.client.force_login(self.user)
        list_response = self.client.get(reverse("inventory_products_list"))
        self.assertContains(list_response, reverse("inventory_products_import"))
        stock_list = self.client.get(reverse("inventory_stock_list"))
        self.assertContains(stock_list, reverse("inventory_stock_import"))
        page = self.client.get(reverse("inventory_products_import"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Import products")
        bad = "sku,name,sale_price\nX-1,X Widget,abc\n"
        preview = self.client.post(reverse("inventory_products_import"), {"stage": "preview", "file": self._upload(bad)})
        self.assertEqual(preview.status_code, 200)
        self.assertContains(preview, "1 row(s) have errors")
        self.assertContains(preview, "Sale price must be a number.")
        self.assertNotContains(preview, "Save 1 row(s)")
        self.assertEqual(Product.all_objects.filter(company=self.company, sku="X-1").count(), 0)
        good = "sku,name,sale_price\nX-1,X Widget,7.50\n"
        preview = self.client.post(reverse("inventory_products_import"), {"stage": "preview", "file": self._upload(good)})
        self.assertContains(preview, "No errors")
        self.assertContains(preview, "Save 1 row(s)")
        self.assertEqual(Product.all_objects.filter(company=self.company, sku="X-1").count(), 0)
        saved = self.client.post(reverse("inventory_products_import"), {"stage": "import", "csv_text": good})
        self.assertEqual(saved.status_code, 302)
        self.assertEqual(saved["Location"], reverse("inventory_products_list"))
        product = Product.all_objects.get(company=self.company, sku="X-1")
        self.assertEqual(product.sale_price, Decimal("7.50"))
        tampered = self.client.post(reverse("inventory_products_import"), {"stage": "import", "csv_text": bad})
        self.assertEqual(tampered.status_code, 200)
        self.assertContains(tampered, "1 row(s) have errors")
        stock_csv = "sku,warehouse,quantity\nBOLT,WH-001,9\n"
        stock_preview = self.client.post(reverse("inventory_stock_import"), {"stage": "preview", "file": self._upload(stock_csv)})
        self.assertContains(stock_preview, "Save 1 row(s)")
        stock_saved = self.client.post(reverse("inventory_stock_import"), {"stage": "import", "csv_text": stock_csv})
        self.assertEqual(stock_saved.status_code, 302)
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("9.00"))
        missing = self.client.post(reverse("inventory_products_import"), {"stage": "preview"})
        self.assertContains(missing, "Choose a CSV file to check.")
        self.assertEqual(ProductCategory.all_objects.filter(company=self.company).count(), 0)


class LowStockTaskTests(TestCase):
    """Celery task creates one low-stock notification per product and day."""

    def setUp(self):
        cache.clear()
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Task Stock Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.admin = User.objects.create_user(
            email="stockadmin@task.test", password="Str0ngPass!234", first_name="Stock",
            company=self.company, role=Role.get_default("administrator"),
        )
        self.product = Product.all_objects.create(
            company=self.company, sku="LOW-1", name="Low Widget", cost_price=Decimal("1.00"),
            sale_price=Decimal("2.00"), reorder_level=Decimal("10"),
        )
        services.receive_stock(self.product, self.warehouse, 2, Decimal("1.00"))

    def tearDown(self):
        cache.clear()

    def test_check_low_stock_notifies_once(self):
        sent = check_low_stock.apply().get()
        self.assertEqual(sent, 1)
        notification = Notification.all_objects.get(recipient=self.admin)
        self.assertEqual(notification.title, "Low stock alert")
        self.assertIn(self.product.name, notification.message)
        self.assertEqual(check_low_stock.apply().get(), 0)
        self.assertEqual(Notification.all_objects.filter(recipient=self.admin).count(), 1)


class ProductOpeningStockTests(TestCase):
    """Opening stock is entered when a product is created and shown from inventory."""

    def setUp(self):
        self.company = Company.objects.create(name="Opening Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.other = Warehouse.all_objects.create(company=self.company, name="Annex", code="WH-002")
        self.user = User.objects.create_user(
            email="opening@stock.test", password="Str0ngPass!234", company=self.company, is_staff=True
        )

    def _form_data(self, **extra):
        data = {
            "sku": "OPEN-1",
            "name": "Opening Product",
            "unit": "pcs",
            "product_type": "goods",
            "cost_price": "4.50",
            "sale_price": "9.00",
            "tax_rate": "0",
            "reorder_level": "0",
            "is_active": "on",
        }
        data.update(extra)
        return data

    def test_create_product_with_opening_stock(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse("inventory_products_create"))
        self.assertContains(page, "Opening quantity")
        self.assertContains(page, "Opening warehouse")
        response = self.client.post(
            reverse("inventory_products_create"),
            self._form_data(opening_quantity="15", opening_warehouse=self.warehouse.pk),
        )
        self.assertEqual(response.status_code, 302)
        product = Product.all_objects.get(company=self.company, sku="OPEN-1")
        self.assertEqual(services.stock_on_hand(product, self.warehouse), Decimal("15.00"))
        item = StockItem.all_objects.get(product=product, warehouse=self.warehouse)
        self.assertEqual(item.unit_cost, Decimal("4.50"))
        move = StockMove.all_objects.get(product=product)
        self.assertEqual(move.move_type, "in")
        self.assertEqual(move.reason, "Opening stock")
        self.assertEqual(move.reference, "OPENING")
        detail = self.client.get(reverse("inventory_products_detail", args=[product.pk]))
        self.assertContains(detail, "Stock on hand")
        self.assertContains(detail, "15.00")
        listing = self.client.get(reverse("inventory_products_list"))
        self.assertContains(listing, "15.00")

    def test_update_product_does_not_change_stock(self):
        product = Product.all_objects.create(company=self.company, sku="OPEN-2", name="Existing")
        services.receive_stock(product, self.warehouse, 5, user=self.user, reason="Opening stock")
        moves = StockMove.all_objects.filter(product=product).count()
        self.client.force_login(self.user)
        page = self.client.get(reverse("inventory_products_update", args=[product.pk]))
        self.assertNotContains(page, "Opening quantity")
        response = self.client.post(
            reverse("inventory_products_update", args=[product.pk]),
            self._form_data(sku="OPEN-2", name="Existing Updated", opening_quantity="99", opening_warehouse=self.other.pk),
        )
        self.assertEqual(response.status_code, 302)
        product.refresh_from_db()
        self.assertEqual(product.name, "Existing Updated")
        self.assertEqual(services.stock_on_hand(product), Decimal("5.00"))
        self.assertEqual(StockMove.all_objects.filter(product=product).count(), moves)

    def test_opening_stock_requires_an_active_warehouse(self):
        self.client.force_login(self.user)
        Warehouse.all_objects.filter(company=self.company).delete()
        response = self.client.post(
            reverse("inventory_products_create"),
            self._form_data(opening_quantity="5"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose an active warehouse for the opening stock.")
        self.assertFalse(Product.all_objects.filter(company=self.company, sku="OPEN-1").exists())

    def test_product_import_adds_opening_stock_for_new_products_only(self):
        existing = Product.all_objects.create(company=self.company, sku="BOLT", name="Bolt")
        services.receive_stock(existing, self.warehouse, 2, user=self.user, reason="Opening stock")
        text = (
            "sku,name,quantity,warehouse\n"
            "NEW-STK,New Stock Item,7,WH-002\n"
            "NEW-DEF,Default Stock Item,4,\n"
            "BOLT,Bolt,9,\n"
        )
        result = imports.validate_products(self.company, text)
        self.assertTrue(result["can_import"], result["rows"])
        self.assertIn("Opening stock 7.00 at WH-002.", result["rows"][0]["detail"])
        self.assertIn("Opening stock 4.00 at WH-001.", result["rows"][1]["detail"])
        self.assertIn("Quantity is ignored for existing products.", result["rows"][2]["detail"])
        imports.apply_products(self.company, self.user, text)
        new = Product.all_objects.get(company=self.company, sku="NEW-STK")
        default = Product.all_objects.get(company=self.company, sku="NEW-DEF")
        self.assertEqual(services.stock_on_hand(new, self.other), Decimal("7.00"))
        self.assertEqual(services.stock_on_hand(default, self.warehouse), Decimal("4.00"))
        self.assertEqual(services.stock_on_hand(existing), Decimal("2.00"))
        self.assertEqual(StockMove.all_objects.get(product=new).reason, "Opening stock")
        self.assertEqual(StockMove.all_objects.filter(product=existing).count(), 1)

    def test_product_import_checks_opening_quantity_rows(self):
        text = (
            "sku,name,type,quantity,warehouse\n"
            "BAD-QTY,Bad Quantity,goods,-2,\n"
            "SERVICE-1,Service Item,service,3,\n"
            "BAD-WH,Bad Warehouse,goods,3,WH-999\n"
        )
        result = imports.validate_products(self.company, text)
        self.assertFalse(result["can_import"])
        self.assertIn("Quantity cannot be negative.", result["rows"][0]["errors"])
        self.assertIn("Quantity applies to goods products only.", result["rows"][1]["errors"])
        self.assertIn("No active warehouse has code or name WH-999.", result["rows"][2]["errors"])

