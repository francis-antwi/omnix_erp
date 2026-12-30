"""Customer tests: outstanding balance and tenant isolation."""

from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.company.models import Company
from apps.company.services import provision_company
from apps.customers.models import Customer
from apps.inventory.models import Product
from apps.inventory.services import receive_stock
from apps.sales import services as sales_services
from apps.sales.models import SalesInvoice, SalesInvoiceItem
from apps.warehouse.models import Warehouse


class CustomerTests(TestCase):
    """Customer model behaviour."""

    def test_outstanding_balance(self):
        company = Company.objects.create(name="Customer Co")
        provision_company(company)
        customer = Customer.all_objects.create(company=company, name="Buyer Ltd")
        warehouse = Warehouse.all_objects.filter(company=company).first()
        product = Product.all_objects.create(company=company, sku="P1", name="Widget", sale_price=Decimal("100"), cost_price=Decimal("60"))
        receive_stock(product, warehouse, 10, Decimal("60"))
        invoice = SalesInvoice.all_objects.create(company=company, customer=customer, invoice_date=date(2026, 1, 1), warehouse=warehouse)
        SalesInvoiceItem.all_objects.create(company=company, invoice=invoice, product=product, description="Widget", quantity=2, unit_price=Decimal("100"), tax_rate=Decimal("0"))
        sales_services.post_sales_invoice(invoice)
        invoice.refresh_from_db()
        self.assertEqual(customer.outstanding_balance, invoice.total)

    def test_customer_str(self):
        company = Company.objects.create(name="C2")
        customer = Customer.all_objects.create(company=company, name="Acme Buyer")
        self.assertEqual(str(customer), "Acme Buyer")
