"""Tests for core utilities: health check, encryption, validators, search, template tags, CRUD and storage."""

import io
import time
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import Role, User
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError
from apps.core.search import global_search, registered_searches, search_model
from apps.core.storage import CloudinaryMediaStorage, cloudinary_configured
from apps.core.tasks import ping
from apps.core.templatetags import erp as erp_tags
from apps.core.utils import decrypt_value, encrypt_value, money, qr_code_data_uri
from apps.core.validators import (
    ALLOWED_DOCUMENT_EXTENSIONS,
    ComplexityPasswordValidator,
    validate_document_extension,
    validate_file_size,
    validate_image_extension,
)
from apps.customers.models import Customer


class CoreUtilityTests(TestCase):
    """Core utility behaviour."""

    def test_encryption_roundtrip(self):
        secret = "super-secret-value"
        cipher = encrypt_value(secret)
        self.assertNotEqual(cipher, secret)
        self.assertEqual(decrypt_value(cipher), secret)
        self.assertEqual(decrypt_value("not-encrypted"), "not-encrypted")

    def test_qr_code_data_uri(self):
        uri = qr_code_data_uri("otpauth://totp/test")
        self.assertTrue(uri.startswith("data:image/png;base64,"))

    def test_money(self):
        self.assertEqual(money(Decimal("1234.5")), "1,234.50")

    def test_celery_ping(self):
        self.assertEqual(ping.apply().get(), "pong")

    def test_business_rule_error_is_exception(self):
        with self.assertRaises(BusinessRuleError):
            raise BusinessRuleError("rule broken")


class HealthCheckTests(TestCase):
    """Health endpoint."""

    def test_healthz_ok(self):
        response = Client().get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response.json()["database"], "ok")

    @override_settings(ROOT_URLCONF="config.urls")
    def test_home_redirects_to_login(self):
        response = Client().get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])


class ValidatorTests(TestCase):
    """Reusable validators."""

    def test_complexity_password_validator(self):
        validator = ComplexityPasswordValidator()
        with self.assertRaises(ValidationError):
            validator.validate("onlyletters")
        with self.assertRaises(ValidationError):
            validator.validate("12345678")
        validator.validate("abc12345")
        self.assertIn("letter", validator.get_help_text())

    def test_file_size_validator(self):
        upload = SimpleUploadedFile("data.csv", b"abc")
        validate_file_size(upload)
        with override_settings(MAX_UPLOAD_SIZE_MB=0):
            with self.assertRaises(ValidationError):
                validate_file_size(upload)

    def test_extension_validators(self):
        validate_document_extension(SimpleUploadedFile("doc.pdf", b"x"))
        validate_image_extension(SimpleUploadedFile("pic.PNG", b"x"))
        with self.assertRaises(ValidationError):
            validate_document_extension(SimpleUploadedFile("bad.exe", b"x"))
        with self.assertRaises(ValidationError):
            validate_image_extension(SimpleUploadedFile("script.js", b"x"))
        self.assertIn("pdf", ALLOWED_DOCUMENT_EXTENSIONS)


class SearchTests(TestCase):
    """Global search over registered models with tenant scoping."""

    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Search Co")
        self.other_company = Company.objects.create(name="Other Co")
        provision_company(self.company)
        provision_company(self.other_company)
        self.user = User.objects.create_user(
            email="finder@search.test", password="Str0ngPass!234", first_name="Find",
            company=self.company, role=Role.get_default("administrator"),
        )
        self.employee = User.objects.create_user(
            email="plain@search.test", password="Str0ngPass!234", first_name="Plain",
            company=self.company, role=Role.get_default("employee"),
        )
        self.customer = Customer.all_objects.create(company=self.company, name="Findable Buyer")
        Customer.all_objects.create(company=self.other_company, name="Findable Foreign Buyer")

    def test_registry_has_models(self):
        self.assertTrue(registered_searches())

    def test_global_search_finds_only_active_company(self):
        groups = global_search("Findable", self.company, user=self.user)
        labels = [r["label"] for g in groups for r in g["results"]]
        self.assertIn("Findable Buyer", labels)
        self.assertNotIn("Findable Foreign Buyer", labels)

    def test_short_or_empty_query_returns_nothing(self):
        self.assertEqual(global_search("", self.company, user=self.user), [])
        self.assertEqual(global_search("a", self.company, user=self.user), [])

    def test_user_without_permission_gets_no_results(self):
        self.assertEqual(global_search("Findable", self.company, user=self.employee), [])
        self.assertEqual(global_search("Findable", None, user=self.user), [])
        self.assertEqual(global_search("Findable", self.company, user=None), global_search("Findable", self.company))

    def test_search_model_respects_limit_and_url(self):
        entry = {"model": Customer, "fields": ["name"], "label": "Customers", "url_name": "customers_customers_detail", "app_label": "customers"}
        for index in range(4):
            Customer.all_objects.create(company=self.company, name=f"Limit Probe {index}")
        results = search_model(entry, "Limit Probe", self.company, limit=2)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["module"], "Customers")
        self.assertTrue(results[0]["url"].startswith("/customers/customers/"))

    def test_search_views_require_login_and_render(self):
        self.assertEqual(self.client.get(reverse("global_search")).status_code, 302)
        self.client.force_login(self.user)
        page = self.client.get(reverse("global_search"), {"q": "Findable"})
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Findable Buyer")
        suggest = self.client.get(reverse("search_suggest"), {"q": "Findable"})
        self.assertEqual(suggest.status_code, 200)
        labels = [r["label"] for g in suggest.json()["groups"] for r in g["results"]]
        self.assertIn("Findable Buyer", labels)
        empty = self.client.get(reverse("search_suggest"))
        self.assertEqual(empty.json(), {"query": "", "groups": []})


class TemplateTagTests(TestCase):
    """Template filters used by list and detail screens."""

    def setUp(self):
        self.company = Company.objects.create(name="Tag Co")
        self.customer = Customer.all_objects.create(company=self.company, name="Tag Buyer")

    def test_field_and_display_value(self):
        self.assertEqual(erp_tags.field_value(self.customer, "name"), "Tag Buyer")
        self.assertEqual(erp_tags.field_value(self.customer, "missing.path"), "")
        self.assertEqual(erp_tags.display_value(self.customer, "name"), "Tag Buyer")
        self.assertEqual(erp_tags.display_value(self.customer, "pk"), self.customer.pk)
        self.assertEqual(erp_tags.display_value(None, "name"), "")
        self.assertEqual(erp_tags.display_value(self.customer, "unknown"), "")

    def test_simple_filters(self):
        self.assertEqual(erp_tags.get_item({"a": 1}, "a"), 1)
        self.assertIsNone(erp_tags.get_item("not-a-dict", "a"))
        self.assertEqual(erp_tags.pct(25, 200), 12.5)
        self.assertEqual(erp_tags.pct(1, 0), 0)
        self.assertEqual(erp_tags.pct("bad", 10), 0)
        self.assertEqual(erp_tags.currency(1234.5), "$1,234.50")
        self.assertEqual(erp_tags.currency("bad", "€"), "€0.00")
        self.assertIn("text-bg-success", erp_tags.status_badge("Paid"))
        self.assertIn("text-bg-warning", erp_tags.status_badge("pending"))
        self.assertIn("text-bg-danger", erp_tags.status_badge("overdue"))
        self.assertIn("text-bg-info", erp_tags.status_badge("shipped"))
        self.assertIn("text-bg-secondary", erp_tags.status_badge("unknown"))
        self.assertIn("—", erp_tags.status_badge(None))

    def test_permission_tags(self):
        Role.ensure_defaults()
        user = User.objects.create_user(email="tag@search.test", password="Str0ngPass!234", first_name="Tag", company=self.company, role=Role.get_default("administrator"))
        self.assertTrue(erp_tags.can(user, "customers.view"))
        self.assertTrue(erp_tags.has_perm(user, "customers.create"))
        self.assertFalse(erp_tags.has_perm(None, "customers.view"))


class CrudViewTests(TestCase):
    """Generic module screens: access, search, tenant stamping and delete."""

    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Crud Co")
        self.other_company = Company.objects.create(name="Crud Other")
        provision_company(self.company)
        provision_company(self.other_company)
        self.admin = User.objects.create_user(
            email="crud@crud.test", password="Str0ngPass!234", first_name="Crud",
            company=self.company, role=Role.get_default("administrator"),
        )
        self.employee = User.objects.create_user(
            email="crud-emp@crud.test", password="Str0ngPass!234", first_name="Emp",
            company=self.company, role=Role.get_default("employee"),
        )
        self.foreign = Customer.all_objects.create(company=self.other_company, name="Hidden Buyer")

    def test_list_search_and_tenant_filter(self):
        Customer.all_objects.create(company=self.company, name="Visible Buyer")
        self.client.force_login(self.admin)
        page = self.client.get(reverse("customers_customers_list"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Visible Buyer")
        self.assertNotContains(page, "Hidden Buyer")
        searched = self.client.get(reverse("customers_customers_list"), {"q": "Hidden"})
        self.assertEqual(searched.status_code, 200)
        self.assertNotContains(searched, "Hidden Buyer")
        found = self.client.get(reverse("customers_customers_list"), {"q": "Visible"})
        self.assertContains(found, "Visible Buyer")

    def test_requires_login_and_permission(self):
        self.assertEqual(self.client.get(reverse("customers_customers_list")).status_code, 302)
        self.client.force_login(self.employee)
        self.assertEqual(self.client.get(reverse("customers_customers_list")).status_code, 403)

    def test_create_update_detail_and_delete(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("customers_customers_create")).status_code, 200)
        payload = {"name": "New Buyer", "customer_type": "company", "credit_limit": "0", "payment_terms_days": "30", "is_active": "on"}
        response = self.client.post(reverse("customers_customers_create"), payload)
        self.assertEqual(response.status_code, 302)
        created = Customer.all_objects.get(company=self.company, name="New Buyer")
        self.assertEqual(created.created_by, self.admin)
        detail = self.client.get(reverse("customers_customers_detail", args=[created.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "New Buyer")
        self.assertEqual(self.client.get(reverse("customers_customers_detail", args=[self.foreign.pk])).status_code, 404)
        payload["name"] = "Renamed Buyer"
        self.assertEqual(self.client.post(reverse("customers_customers_update", args=[created.pk]), payload).status_code, 302)
        created.refresh_from_db()
        self.assertEqual(created.name, "Renamed Buyer")
        self.assertEqual(self.client.get(reverse("customers_customers_delete", args=[created.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("customers_customers_delete", args=[created.pk])).status_code, 302)
        self.assertFalse(Customer.all_objects.filter(pk=created.pk).exists())

    def test_session_timeout_logs_out_idle_user(self):
        self.client.force_login(self.admin)
        session = self.client.session
        session["last_activity"] = time.time() - 100000
        session.save()
        response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])


class CloudinaryStorageTests(TestCase):
    """Cloudinary-backed media storage without network calls."""

    def test_configured_flag(self):
        with override_settings(CLOUDINARY_URL=""):
            self.assertFalse(cloudinary_configured())
        with override_settings(CLOUDINARY_URL="cloudinary://key:secret@demo"):
            self.assertTrue(cloudinary_configured())

    def test_name_helpers(self):
        storage = CloudinaryMediaStorage()
        self.assertEqual(storage.get_valid_name("avatars/pic.png"), "pic.png")
        self.assertEqual(storage.get_available_name("avatars/pic.png"), "avatars/pic.png")
        self.assertEqual(CloudinaryMediaStorage._split("image/erp/logo"), ("image", "erp/logo"))
        self.assertEqual(CloudinaryMediaStorage._split("raw/report.pdf"), ("raw", "report.pdf"))
        self.assertEqual(CloudinaryMediaStorage._split("plain.png"), ("image", "plain.png"))
        self.assertFalse(storage.exists("anything"))

    @override_settings(CLOUDINARY_URL="cloudinary://123456789012345:abcdefghijklmnopqrstuvwxyz@demo")
    def test_save_url_delete_and_size_with_mocked_client(self):
        storage = CloudinaryMediaStorage()
        image = SimpleUploadedFile("logo.png", b"png-bytes", content_type="image/png")
        with patch("cloudinary.uploader.upload", return_value={"public_id": "erp/image/logo"}) as upload:
            saved = storage._save("logo.png", image)
        self.assertEqual(saved, "image/erp/image/logo")
        self.assertEqual(upload.call_args.kwargs["resource_type"], "image")
        with patch("cloudinary.CloudinaryResource.build_url", return_value="https://res.cloudinary.com/demo/image/upload/logo.png"):
            self.assertEqual(storage.url(saved), "https://res.cloudinary.com/demo/image/upload/logo.png")
        with patch("cloudinary.uploader.destroy") as destroy:
            storage.delete(saved)
        destroy.assert_called_once_with("erp/image/logo", resource_type="image", invalidate=True)
        with patch("cloudinary.api.resource", return_value={"bytes": 42}):
            self.assertEqual(storage.size(saved), 42)
        with patch("cloudinary.api.resource", side_effect=RuntimeError("down")):
            self.assertEqual(storage.size(saved), 0)


class ProtectedMediaTests(TestCase):
    """Uploaded media is served only to signed-in users."""

    def test_media_requires_login(self):
        response = Client().get("/media/missing.png")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_signed_in_user_gets_404_for_missing_file(self):
        Role.ensure_defaults()
        company = Company.objects.create(name="Media Co")
        user = User.objects.create_user(email="media@media.test", password="Str0ngPass!234", first_name="Media", company=company, role=Role.get_default("administrator"))
        self.client.force_login(user)
        self.assertEqual(self.client.get("/media/missing.png").status_code, 404)
        cache.clear()


class ModuleImportTests(TestCase):
    """Generic CSV and Excel batch upload on every writable module screen."""

    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Import Co")
        provision_company(self.company)
        self.admin = User.objects.create_user(
            email="import@import.test", password="Str0ngPass!234", first_name="Import",
            company=self.company, role=Role.get_default("administrator"),
        )
        self.employee = User.objects.create_user(
            email="import-emp@import.test", password="Str0ngPass!234", first_name="Emp",
            company=self.company, role=Role.get_default("employee"),
        )
        self.client.force_login(self.admin)

    def _csv(self, text, name="batch.csv"):
        return SimpleUploadedFile(name, text.encode("utf-8"), content_type="text/csv")

    def _xlsx(self, rows):
        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        for row in rows:
            sheet.append(row)
        buffer = io.BytesIO()
        workbook.save(buffer)
        return SimpleUploadedFile(
            "batch.xlsx", buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    def test_import_links_and_pages_for_modules(self):
        customers_list = self.client.get(reverse("customers_customers_list"))
        self.assertContains(customers_list, reverse("customers_customers_import"))
        self.assertContains(customers_list, "Batch Upload")
        self.assertEqual(self.client.get(reverse("customers_customers_import")).status_code, 200)
        self.assertEqual(self.client.get(reverse("hr_employees_import")).status_code, 200)
        products_list = self.client.get(reverse("inventory_products_list"))
        self.assertContains(products_list, reverse("inventory_products_import"))
        grns_list = self.client.get(reverse("procurement_grns_list"))
        self.assertNotContains(grns_list, "Batch Upload")
        from django.urls import NoReverseMatch

        with self.assertRaises(NoReverseMatch):
            reverse("procurement_grns_import")

    def test_preview_then_save_customers_csv(self):
        bad = "Name;Type;Active\nCsv Buyer;alien;maybe\n"
        preview = self.client.post(reverse("customers_customers_import"), {"stage": "preview", "file": self._csv(bad)})
        self.assertEqual(preview.status_code, 200)
        self.assertContains(preview, "1 row(s) have errors")
        self.assertContains(preview, "must be yes or no.")
        self.assertNotContains(preview, "Save 1 row(s)")
        self.assertEqual(Customer.all_objects.filter(company=self.company, name="Csv Buyer").count(), 0)
        good = "name,Type,Active\nCsv Buyer,Company,yes\n"
        preview = self.client.post(reverse("customers_customers_import"), {"stage": "preview", "file": self._csv(good)})
        self.assertContains(preview, "No errors")
        self.assertContains(preview, "Save 1 row(s)")
        self.assertEqual(Customer.all_objects.filter(company=self.company, name="Csv Buyer").count(), 0)
        saved = self.client.post(reverse("customers_customers_import"), {"stage": "import", "csv_text": good})
        self.assertEqual(saved.status_code, 302)
        self.assertEqual(saved["Location"], reverse("customers_customers_list"))
        customer = Customer.all_objects.get(company=self.company, name="Csv Buyer")
        self.assertEqual(customer.customer_type, "company")
        self.assertTrue(customer.is_active)
        self.assertEqual(customer.created_by, self.admin)
        tampered = self.client.post(reverse("customers_customers_import"), {"stage": "import", "csv_text": bad})
        self.assertEqual(tampered.status_code, 200)
        self.assertContains(tampered, "1 row(s) have errors")
        self.assertEqual(Customer.all_objects.filter(company=self.company, name="Csv Buyer").count(), 1)

    def test_relation_lookup_and_excel_upload(self):
        from apps.hr.models import Department, Employee

        Department.all_objects.create(company=self.company, name="Finance", code="FIN")
        upload = self._xlsx(
            [
                ["First name", "Last name", "Department", "Basic salary"],
                ["Ada", "Lovelace", "Finance", 1200.5],
            ]
        )
        preview = self.client.post(reverse("hr_employees_import"), {"stage": "preview", "file": upload})
        self.assertEqual(preview.status_code, 200)
        self.assertContains(preview, "No errors")
        self.assertContains(preview, "Save 1 row(s)")
        saved = self.client.post(reverse("hr_employees_import"), {"stage": "import", "csv_text": preview.context["csv_text"]})
        self.assertEqual(saved.status_code, 302)
        employee = Employee.all_objects.get(company=self.company, first_name="Ada")
        self.assertEqual(employee.department.name, "Finance")
        self.assertEqual(employee.basic_salary, Decimal("1200.50"))
        self.assertTrue(employee.employee_number.startswith("EMP-"))

    def test_file_and_permission_errors(self):
        page = self.client.get(reverse("customers_customers_import"))
        self.assertContains(page, "Batch upload: Customer")
        self.assertContains(page, "Blank template")
        template = self.client.get(reverse("customers_customers_import"), {"template": 1})
        self.assertEqual(template["Content-Type"], "text/csv")
        self.assertIn("name,customer_type", template.content.decode())
        missing = self.client.post(reverse("customers_customers_import"), {"stage": "preview"})
        self.assertContains(missing, "Choose a CSV or Excel file to check.")
        empty = self.client.post(reverse("customers_customers_import"), {"stage": "preview", "file": self._csv("")})
        self.assertContains(empty, "The file is empty.")
        nocoll = self.client.post(reverse("customers_customers_import"), {"stage": "preview", "file": self._csv("email\na@b.test\n")})
        self.assertContains(nocoll, "Missing required column(s): Name.")
        old = self.client.post(reverse("customers_customers_import"), {"stage": "preview", "file": self._csv("name\nX\n", name="old.xls")})
        self.assertContains(old, "Old .xls files are not supported")
        self.client.force_login(self.employee)
        self.assertEqual(self.client.get(reverse("customers_customers_import")).status_code, 403)
        forbidden = self.client.post(reverse("customers_customers_import"), {"stage": "preview", "file": self._csv("name\nX\n")})
        self.assertEqual(forbidden.status_code, 403)
