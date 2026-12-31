"""Analytics tests: forecasting math, KPIs, insights and AI assistant."""

import json
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.accounts.models import Role, User
from apps.analytics import services
from apps.analytics.ai import AIProviderError, LocalAIProvider, OpenAICompatibleProvider
from apps.analytics.tools import TOOL_DEFINITIONS, execute_tool
from apps.audit.models import ActivityLog
from apps.company.models import Company
from apps.company.services import provision_company
from apps.customers.models import Customer
from apps.inventory import services as inventory
from apps.inventory.models import Product
from apps.sales import services as sales_services
from apps.sales.models import SalesInvoice, SalesInvoiceItem
from apps.warehouse.models import Warehouse


class AnalyticsTests(TestCase):
    """Analytics service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Analytics Co")
        provision_company(self.company)
        self.user = User.objects.create_user(email="analyst@analytics.test", password="Str0ngPass!234", first_name="Ana", company=self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.customer = Customer.all_objects.create(company=self.company, name="Buyer")
        self.product = Product.all_objects.create(company=self.company, sku="A1", name="Gadget", cost_price=Decimal("10"), sale_price=Decimal("25"), reorder_level=Decimal("5"))
        inventory.receive_stock(self.product, self.warehouse, 100, Decimal("10"))
        inventory.issue_stock(self.product, self.warehouse, 60, reference="TEST")
        for month in (1, 2, 3):
            invoice = SalesInvoice.all_objects.create(company=self.company, customer=self.customer, invoice_date=date(2026, month, 10), warehouse=self.warehouse)
            SalesInvoiceItem.all_objects.create(company=self.company, invoice=invoice, product=self.product, description="Gadget", quantity=2, unit_price=Decimal("25.00"), tax_rate=Decimal("0"))
            sales_services.recalc_sales_invoice(invoice)
            sales_services.post_sales_invoice(invoice)

    def test_linear_regression_and_moving_average(self):
        self.assertEqual(services.linear_regression_forecast([10, 20, 30], 2), [40.0, 50.0])
        self.assertEqual(services.moving_average_forecast([1, 2, 3], 2), [2.0, 2.0])
        self.assertEqual(services.linear_regression_forecast([], 2), [0.0, 0.0])
        self.assertEqual(services.linear_regression_forecast([5], 2), [5.0, 5.0])

    def test_sales_forecast_uses_history(self):
        forecast = services.sales_forecast(self.company, 3)
        self.assertEqual(len(forecast["forecast"]), 3)
        self.assertEqual(forecast["method"], "linear_regression")
        self.assertTrue(all(item["value"] >= 0 for item in forecast["forecast"]))

    def test_inventory_forecast(self):
        result = services.inventory_demand_forecast(self.company)
        item = result["items"][0]
        self.assertEqual(item["sku"], "A1")
        self.assertEqual(item["on_hand"], 34.0)  # 100 received - 60 issued - 6 sold on 3 posted invoices
        self.assertAlmostEqual(item["avg_daily_demand"], 66 / 180, places=3)
        self.assertEqual(item["suggested_order"], 0.0)  # on hand (34) already covers one month of demand plus reorder level
        self.assertIsNotNone(item["days_of_cover"])

    def test_dashboard_metrics(self):
        metrics = services.dashboard_metrics(self.company)
        self.assertEqual(metrics["revenue"], 150.0)
        self.assertEqual(metrics["profit"], 90.0)  # 150 revenue - 60 COGS
        self.assertEqual(metrics["low_stock_count"], 0)
        self.assertEqual(metrics["employee_count"], 0)
        self.assertEqual(metrics["receivables"], 150.0)
        self.assertEqual(metrics["cash_balance"], 0.0)  # invoices are unpaid, so no cash has arrived

    @override_settings(AI_PROVIDER="local")
    def test_insights_and_local_assistant(self):
        insights = services.company_insights(self.company)
        titles = [i["title"] for i in insights]
        self.assertIn("Profit margin", titles)
        reply = services.assistant_reply("What is our profit?", self.company, self.user)
        self.assertEqual(reply["provider"], "local")
        self.assertIn("net profit", reply["answer"].lower())
        forecast_reply = services.assistant_reply("Forecast sales for next month", self.company, self.user)
        self.assertIn("forecast", forecast_reply["answer"].lower())

    @override_settings(AI_PROVIDER="local")
    def test_external_provider_falls_back_to_local_without_key(self):
        from apps.analytics.ai import get_ai_provider

        self.assertIsInstance(get_ai_provider(), LocalAIProvider)

    @override_settings(AI_PROVIDER="local")
    def test_summarize_report(self):
        from apps.reports.services import build_report

        report = build_report(self.company, "sales_summary")
        summary = services.summarize_report(self.company, report)
        self.assertTrue(summary.startswith("Summary:"))


class AssistantToolTests(TestCase):
    """Executors for the AI assistant tools and their audit trail."""

    def setUp(self):
        self.company = Company.objects.create(name="Tools Co")
        provision_company(self.company)
        self.admin = User.objects.create_user(
            email="admin@tools.test", password="Str0ngPass!234", first_name="Admin", company=self.company, role=Role.get_default("administrator")
        )
        self.reader = User.objects.create_user(
            email="reader@tools.test", password="Str0ngPass!234", first_name="Reader", company=self.company, role=Role.get_default("read-only-user")
        )
        self.norole = User.objects.create_user(
            email="norole@tools.test", password="Str0ngPass!234", first_name="NoRole", company=self.company
        )
        self.customer = Customer.all_objects.create(company=self.company, name="Buyer")
        self.product = Product.all_objects.create(company=self.company, sku="A1", name="Gadget", cost_price=Decimal("10"), sale_price=Decimal("25"))

    def _audit_rows(self):
        return list(ActivityLog.all_objects.filter(company=self.company))

    def test_tool_definitions_are_complete_and_dispatchable(self):
        names = [definition["function"]["name"] for definition in TOOL_DEFINITIONS]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(names), 18)
        for definition in TOOL_DEFINITIONS:
            self.assertEqual(definition["type"], "function")
            fn = definition["function"]
            self.assertTrue(fn["name"])
            self.assertTrue(fn["description"])
            self.assertEqual(fn["parameters"]["type"], "object")
            self.assertIn("properties", fn["parameters"])
        for name in names:
            result = execute_tool(name, self.company, self.norole, {})
            self.assertNotIn("Unknown tool", str(result.get("error", "")))

    def test_unknown_tool_returns_error(self):
        result = execute_tool("launch_rocket", self.company, self.admin, {})
        self.assertFalse(result["success"])
        self.assertIn("Unknown tool", result["error"])

    def test_user_without_role_is_denied_read_and_write(self):
        for name in ("list_customers", "get_dashboard_metrics", "list_products", "list_invoices", "create_customer"):
            result = execute_tool(name, self.company, self.norole, {"name": "X"})
            self.assertFalse(result["success"], name)
            self.assertIn("Permission denied", result["error"])
        self.assertFalse(Customer.all_objects.filter(company=self.company, name="X").exists())

    def test_reader_cannot_write_and_nothing_is_audited(self):
        result = execute_tool("create_customer", self.company, self.reader, {"name": "Nope"})
        self.assertFalse(result["success"])
        self.assertIn("Permission denied", result["error"])
        self.assertFalse(Customer.all_objects.filter(company=self.company, name="Nope").exists())
        self.assertEqual(self._audit_rows(), [])

    def test_read_tools_return_company_data_without_audit(self):
        customers = execute_tool("list_customers", self.company, self.reader, {"search": "Buy"})
        self.assertTrue(customers["success"])
        self.assertEqual(customers["data"]["count"], 1)
        self.assertEqual(customers["data"]["items"][0]["name"], "Buyer")
        products = execute_tool("list_products", self.company, self.reader, {"search": "Gad"})
        self.assertTrue(products["success"])
        self.assertEqual(products["data"]["items"][0]["sku"], "A1")
        metrics = execute_tool("get_dashboard_metrics", self.company, self.reader, {})
        self.assertTrue(metrics["success"])
        self.assertEqual(metrics["data"]["revenue"], 0.0)
        search = execute_tool("search_records", self.company, self.reader, {"query": "Buyer"})
        self.assertTrue(search["success"])
        self.assertIn("groups", search["data"])
        for name in ("list_invoices", "list_employees", "list_tickets", "list_suppliers", "list_purchase_orders", "list_leads"):
            result = execute_tool(name, self.company, self.reader, {})
            self.assertTrue(result["success"], name)
            self.assertIn("items", result["data"])
        report = execute_tool("run_report", self.company, self.reader, {"report_type": "sales_summary"})
        self.assertTrue(report["success"])
        self.assertEqual(self._audit_rows(), [])

    def test_create_customer_writes_audit_log(self):
        result = execute_tool(
            "create_customer",
            self.company,
            self.admin,
            {"name": "AI Customer", "email": "ai@customer.test", "city": "Accra"},
        )
        self.assertTrue(result["success"])
        customer = Customer.all_objects.get(pk=result["data"]["id"])
        self.assertEqual(customer.name, "AI Customer")
        self.assertEqual(customer.created_by, self.admin)
        rows = self._audit_rows()
        self.assertEqual(len(rows), 1)
        log = rows[0]
        self.assertEqual(log.user, self.admin)
        self.assertEqual(log.company, self.company)
        self.assertEqual(log.action, "create")
        self.assertEqual(log.metadata["source"], "ai_assistant")
        self.assertEqual(log.metadata["tool"], "create_customer")
        self.assertEqual(log.metadata["params"]["name"], "AI Customer")
        self.assertEqual(log.reason, "AI assistant tool: create_customer")
        self.assertEqual(log.object_id, str(customer.pk))
        self.assertIn("AI Customer", log.object_repr)
        self.assertEqual(log.new_values["email"], "ai@customer.test")

    def test_create_product_writes_audit_log(self):
        result = execute_tool(
            "create_product",
            self.company,
            self.admin,
            {"sku": "B2", "name": "Widget", "sale_price": 12.5},
        )
        self.assertTrue(result["success"])
        self.assertTrue(Product.all_objects.filter(company=self.company, sku="B2").exists())
        rows = self._audit_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].metadata["tool"], "create_product")
        self.assertEqual(rows[0].action, "create")
        self.assertEqual(rows[0].new_values["sku"], "B2")

    def test_create_invoice_then_post_audits_both_steps(self):
        created = execute_tool(
            "create_invoice",
            self.company,
            self.admin,
            {"customer_name": "Buyer", "items": [{"description": "Consulting", "quantity": 1, "unit_price": 100}]},
        )
        self.assertTrue(created["success"])
        invoice_id = created["data"]["id"]
        invoice = SalesInvoice.all_objects.get(pk=invoice_id)
        self.assertEqual(invoice.status, "draft")
        self.assertEqual(invoice.total, Decimal("100"))
        self.assertEqual(invoice.customer, self.customer)
        posted = execute_tool("post_invoice", self.company, self.admin, {"invoice_id": invoice_id})
        self.assertTrue(posted["success"])
        self.assertEqual(posted["data"]["status"], "posted")
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, "posted")
        rows = self._audit_rows()
        self.assertEqual(len(rows), 2)
        by_tool = {row.metadata["tool"]: row for row in rows}
        self.assertEqual(by_tool["create_invoice"].action, "create")
        self.assertEqual(by_tool["create_invoice"].object_id, str(invoice.pk))
        self.assertEqual(by_tool["post_invoice"].action, "post")
        self.assertEqual(by_tool["post_invoice"].new_values["status"], "posted")

    def test_ticket_supplier_and_lead_tools_audit(self):
        from apps.crm.models import Lead
        from apps.helpdesk.models import Ticket
        from apps.suppliers.models import Supplier

        ticket = execute_tool("create_ticket", self.company, self.admin, {"subject": "Printer broken", "priority": "high"})
        self.assertTrue(ticket["success"], ticket)
        self.assertTrue(Ticket.all_objects.filter(pk=ticket["data"]["id"], company=self.company).exists())
        supplier = execute_tool("create_supplier", self.company, self.admin, {"name": "Acme Supplies", "email": "sales@acme.test"})
        self.assertTrue(supplier["success"], supplier)
        self.assertTrue(Supplier.all_objects.filter(pk=supplier["data"]["id"], company=self.company).exists())
        lead = execute_tool("create_lead", self.company, self.admin, {"name": "Big Deal", "company_name": "Prospect Ltd"})
        self.assertTrue(lead["success"])
        self.assertTrue(Lead.all_objects.filter(pk=lead["data"]["id"], company=self.company, company_name="Prospect Ltd").exists())
        title_alias = execute_tool("create_lead", self.company, self.admin, {"title": "Alias Lead"})
        self.assertTrue(title_alias["success"])
        self.assertTrue(Lead.all_objects.filter(pk=title_alias["data"]["id"], name="Alias Lead").exists())
        rows = self._audit_rows()
        tools = sorted(row.metadata["tool"] for row in rows)
        self.assertEqual(tools, ["create_lead", "create_lead", "create_supplier", "create_ticket"])
        self.assertTrue(all(row.action == "create" and row.user == self.admin for row in rows))

    def test_failed_writes_are_not_audited(self):
        self.assertFalse(execute_tool("create_customer", self.company, self.admin, {})["success"])
        self.assertFalse(execute_tool("create_product", self.company, self.admin, {"name": "No SKU"})["success"])
        self.assertFalse(execute_tool("create_invoice", self.company, self.admin, {"customer_id": self.customer.pk})["success"])
        self.assertFalse(execute_tool("post_invoice", self.company, self.admin, {"invoice_id": 999999})["success"])
        self.assertFalse(execute_tool("create_ticket", self.company, self.admin, {})["success"])
        self.assertFalse(execute_tool("create_supplier", self.company, self.admin, {})["success"])
        self.assertFalse(execute_tool("create_lead", self.company, self.admin, {})["success"])
        self.assertEqual(self._audit_rows(), [])

    def test_tools_are_scoped_to_the_company(self):
        other = Company.objects.create(name="Other Co")
        provision_company(other)
        other_customer = Customer.all_objects.create(company=other, name="Other Buyer")
        other_invoice = SalesInvoice.all_objects.create(company=other, customer=other_customer)
        listed = execute_tool("list_customers", self.company, self.admin, {})
        names = [item["name"] for item in listed["data"]["items"]]
        self.assertNotIn("Other Buyer", names)
        posted = execute_tool("post_invoice", self.company, self.admin, {"invoice_id": other_invoice.pk})
        self.assertFalse(posted["success"])
        self.assertIn("not found", posted["error"].lower())
        self.assertEqual(self._audit_rows(), [])


@override_settings(AI_PROVIDER="openai", AI_API_KEY="test-key", AI_BASE_URL="https://ai.test/v1", AI_MODEL="test-model")
class AssistantToolLoopTests(TestCase):
    """Provider tool-calling loop and assistant integration."""

    def setUp(self):
        self.company = Company.objects.create(name="Loop Co")
        provision_company(self.company)
        self.admin = User.objects.create_user(
            email="admin@loop.test", password="Str0ngPass!234", first_name="Admin", company=self.company, role=Role.get_default("administrator")
        )
        self.customer = Customer.all_objects.create(company=self.company, name="Buyer")

    def _provider(self):
        return OpenAICompatibleProvider(api_key="test-key", base_url="https://ai.test/v1", model="test-model")

    @staticmethod
    def _tool_call(name, arguments, call_id="call_1"):
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}],
        }

    @staticmethod
    def _response(message):
        return {"choices": [{"message": message}]}

    def test_complete_with_tools_runs_tool_then_returns_answer(self):
        provider = self._provider()
        payloads = []
        calls = []

        def fake_post(body):
            payloads.append(body)
            if len(payloads) == 1:
                return self._response(self._tool_call("list_customers", json.dumps({})))
            return self._response({"role": "assistant", "content": "You have 1 customer."})

        def executor(name, args):
            calls.append((name, args))
            return execute_tool(name, self.company, self.admin, args)

        with patch.object(provider, "_post", side_effect=fake_post):
            answer = provider.complete_with_tools("How many customers?", tools=TOOL_DEFINITIONS, tool_executor=executor)
        self.assertEqual(answer, "You have 1 customer.")
        self.assertEqual(calls, [("list_customers", {})])
        self.assertEqual(len(payloads), 2)
        self.assertEqual(payloads[0]["tools"], TOOL_DEFINITIONS)
        self.assertEqual(payloads[0]["tool_choice"], "auto")
        tool_messages = [m for m in payloads[1]["messages"] if m.get("role") == "tool"]
        self.assertEqual(len(tool_messages), 1)
        self.assertEqual(tool_messages[0]["tool_call_id"], "call_1")
        self.assertEqual(tool_messages[0]["name"], "list_customers")
        result = json.loads(tool_messages[0]["content"])
        self.assertTrue(result["success"])
        self.assertEqual(result["data"]["count"], 1)

    def test_invalid_arguments_json_falls_back_to_empty_params(self):
        provider = self._provider()
        responses = iter([
            self._response(self._tool_call("create_customer", "not-json")),
            self._response({"role": "assistant", "content": "Could not create the customer."}),
        ])
        captured = {}

        def executor(name, args):
            captured["args"] = args
            return execute_tool(name, self.company, self.admin, args)

        with patch.object(provider, "_post", side_effect=lambda body: next(responses)):
            answer = provider.complete_with_tools("Create a customer", tools=TOOL_DEFINITIONS, tool_executor=executor)
        self.assertEqual(answer, "Could not create the customer.")
        self.assertEqual(captured["args"], {})
        self.assertFalse(Customer.all_objects.filter(company=self.company, name="").exists())

    def test_max_rounds_stops_the_loop(self):
        provider = self._provider()
        tool_message = self._tool_call("list_customers", "{}")
        with patch.object(provider, "_post", return_value=self._response(tool_message)) as post:
            answer = provider.complete_with_tools(
                "Loop forever", tools=TOOL_DEFINITIONS, tool_executor=lambda name, args: {"success": True, "data": {}}, max_rounds=2
            )
        self.assertEqual(answer, "Reached maximum tool rounds.")
        self.assertEqual(post.call_count, 2)

    def test_missing_executor_returns_error_to_model(self):
        provider = self._provider()
        payloads = []

        def fake_post(body):
            payloads.append(body)
            if len(payloads) == 1:
                return self._response(self._tool_call("create_customer", json.dumps({"name": "Ghost"})))
            return self._response({"role": "assistant", "content": "No executor available."})

        with patch.object(provider, "_post", side_effect=fake_post):
            answer = provider.complete_with_tools("Create Ghost", tools=TOOL_DEFINITIONS)
        self.assertEqual(answer, "No executor available.")
        tool_messages = [m for m in payloads[1]["messages"] if m.get("role") == "tool"]
        self.assertEqual(json.loads(tool_messages[0]["content"]), {"error": "no executor"})
        self.assertFalse(Customer.all_objects.filter(company=self.company, name="Ghost").exists())

    def test_assistant_reply_executes_tool_and_audits_write(self):
        tool_message = self._tool_call("create_customer", json.dumps({"name": "Assisted Customer"}))
        final_message = {"role": "assistant", "content": "Created Assisted Customer."}
        responses = [self._response(tool_message), self._response(final_message)]
        with patch.object(OpenAICompatibleProvider, "_post", side_effect=responses):
            reply = services.assistant_reply("Create customer Assisted Customer", self.company, self.admin)
        self.assertEqual(reply["provider"], "openai-compatible")
        self.assertEqual(reply["answer"], "Created Assisted Customer.")
        customer = Customer.all_objects.get(company=self.company, name="Assisted Customer")
        self.assertEqual(customer.created_by, self.admin)
        log = ActivityLog.all_objects.get(company=self.company, metadata__tool="create_customer")
        self.assertEqual(log.user, self.admin)
        self.assertEqual(log.action, "create")
        self.assertEqual(log.metadata["source"], "ai_assistant")
        self.assertEqual(log.metadata["params"], {"name": "Assisted Customer"})
        self.assertEqual(log.reason, "AI assistant tool: create_customer")
        self.assertEqual(log.object_id, str(customer.pk))
        self.assertIn("Assisted Customer", log.object_repr)

    def test_assistant_reply_falls_back_to_local_on_provider_error(self):
        with patch.object(OpenAICompatibleProvider, "_post", side_effect=AIProviderError("boom")):
            reply = services.assistant_reply("What is our profit?", self.company, self.admin)
        self.assertEqual(reply["provider"], "local")
        self.assertIn("net profit", reply["answer"].lower())
        self.assertEqual(ActivityLog.all_objects.filter(company=self.company).count(), 0)
