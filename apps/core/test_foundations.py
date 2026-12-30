"""Tests for shared Phase 1 foundations: numbering, approvals, audit, outbox, idempotency and branch scope."""

from decimal import Decimal

from django.test import RequestFactory, TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.audit.models import ActivityLog
from apps.company.models import Branch, Company
from apps.core import approval_service, branch_scope, document_service, event_service
from apps.core.exceptions import BusinessRuleError
from apps.core.middleware import TenantMiddleware
from apps.core.models import (
    ApprovalAction,
    ApprovalRequest,
    ApprovalRule,
    DocumentNumberingRule,
    DomainEvent,
    IdempotencyKey,
)
from apps.core.tenancy import get_current_branch, set_current_branch, reset_current_branch
from apps.warehouse.models import Warehouse


class FoundationTestCase(TestCase):
    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Foundations Co")
        self.other_company = Company.objects.create(name="Other Foundations Co")
        self.branch = Branch.all_objects.create(company=self.company, name="Main", code="MAIN")
        self.branch_two = Branch.all_objects.create(company=self.company, name="East", code="EAST")
        self.manager = User.objects.create_user(
            email="manager@foundations.test",
            password="Str0ngPass!234",
            first_name="Mgr",
            company=self.company,
            branch=self.branch,
            role=Role.get_default("administrator"),
        )
        self.requester = User.objects.create_user(
            email="requester@foundations.test",
            password="Str0ngPass!234",
            first_name="Req",
            company=self.company,
            branch=self.branch,
            role=Role.get_default("employee"),
        )


class DocumentNumberingTests(FoundationTestCase):
    def test_default_rule_generates_sequential_numbers(self):
        first = document_service.generate_document_number(self.company, "sales_invoice", branch=self.branch)
        second = document_service.generate_document_number(self.company, "sales_invoice", branch=self.branch)
        self.assertEqual(first, "INV-00001")
        self.assertEqual(second, "INV-00002")
        self.assertEqual(DocumentNumberingRule.all_objects.filter(company=self.company).count(), 1)

    def test_configured_rule_uses_prefix_padding_and_suffix(self):
        document_service.configure_numbering(
            self.company, "quotation", "QT", branch=self.branch, padding=3, suffix="/26"
        )
        number = document_service.generate_document_number(self.company, "quotation", branch=self.branch)
        self.assertEqual(number, "QT001/26")

    def test_branch_rule_overrides_company_rule(self):
        document_service.configure_numbering(self.company, "sales_order", "SO", branch=None, padding=4)
        document_service.configure_numbering(self.company, "sales_order", "EAS", branch=self.branch_two, padding=2)
        main_number = document_service.generate_document_number(self.company, "sales_order", branch=self.branch)
        east_number = document_service.generate_document_number(self.company, "sales_order", branch=self.branch_two)
        self.assertEqual(main_number, "SO0001")
        self.assertEqual(east_number, "EAS01")

    def test_rule_sequences_are_isolated_per_company(self):
        document_service.generate_document_number(self.company, "sales_invoice", branch=self.branch)
        other_branch = Branch.all_objects.create(company=self.other_company, name="Main", code="MAIN")
        other = document_service.generate_document_number(self.other_company, "sales_invoice", branch=other_branch)
        self.assertEqual(other, "INV-00001")

    def test_new_rule_creation_records_audit_actor(self):
        rule = document_service.configure_numbering(self.company, "invoice", "INV", user=self.manager)
        self.assertEqual(rule.created_by, self.manager)

    def test_transition_status_rejects_invalid_transition(self):
        rule = document_service.get_numbering_rule(self.company, "sales_invoice", branch=self.branch)
        rule.status = "draft"
        with self.assertRaises(BusinessRuleError):
            document_service.transition_status(rule, "paid", company=self.company)
        self.assertEqual(rule.status, "draft")


class ApprovalEngineTests(FoundationTestCase):
    def test_requires_approval_matches_amount_bands(self):
        approval_service.configure_rule(
            self.company,
            "purchase_order",
            branch=self.branch,
            min_amount=Decimal("5000"),
            requires_approval=True,
            approver_permission="procurement.update",
        )
        self.assertFalse(approval_service.requires_approval(self.company, "purchase_order", branch=self.branch, amount=Decimal("1000")))
        self.assertTrue(approval_service.requires_approval(self.company, "purchase_order", branch=self.branch, amount=Decimal("6000")))
        self.assertFalse(approval_service.requires_approval(self.company, "sales_order", branch=self.branch, amount=Decimal("6000")))

    def test_submit_is_idempotent_by_key(self):
        first = approval_service.submit_for_approval(
            self.company, "purchase_order", "PO-1", requested_by=self.requester, amount=Decimal("100"), idempotency_key="submit-1"
        )
        second = approval_service.submit_for_approval(
            self.company, "purchase_order", "PO-1", requested_by=self.requester, amount=Decimal("100"), idempotency_key="submit-1"
        )
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(ApprovalRequest.all_objects.filter(company=self.company).count(), 1)
        self.assertEqual(ApprovalAction.all_objects.filter(request=first, action="submit").count(), 1)

    def test_requester_cannot_approve_own_request(self):
        req = approval_service.submit_for_approval(
            self.company, "purchase_order", "PO-2", requested_by=self.requester, amount=Decimal("100")
        )
        with self.assertRaises(BusinessRuleError):
            approval_service.approve_request(req, self.requester)
        req.refresh_from_db()
        self.assertEqual(req.status, "pending")

    def test_approver_permission_is_enforced(self):
        approval_service.configure_rule(
            self.company,
            "purchase_order",
            branch=self.branch,
            approver_permission="procurement.update",
        )
        approver = User.objects.create_user(
            email="approver@foundations.test",
            password="Str0ngPass!234",
            first_name="Approver",
            company=self.company,
            branch=self.branch,
            role=Role.get_default("administrator"),
        )
        req = approval_service.submit_for_approval(
            self.company, "purchase_order", "PO-3", requested_by=self.requester, amount=Decimal("100")
        )
        # The employee approver lacks procurement.update.
        self.manager.role = Role.get_default("employee")
        self.manager.save(update_fields=["role"])
        with self.assertRaises(BusinessRuleError):
            approval_service.approve_request(req, self.requester)
        approved = approval_service.approve_request(req, approver, comment="Approved by admin")
        self.assertEqual(approved.status, "approved")
        self.assertEqual(approved.decided_by, approver)
        self.assertIsNotNone(approved.decided_at)
        self.assertTrue(ApprovalAction.all_objects.filter(request=approved, action="approve").exists())
        self.assertTrue(approval_service.is_approved(self.company, "purchase_order", "PO-3"))

    def test_reject_records_decision_and_event(self):
        req = approval_service.submit_for_approval(
            self.company, "purchase_order", "PO-4", requested_by=self.requester, amount=Decimal("100")
        )
        rejected = approval_service.reject_request(req, self.manager, comment="Over budget")
        self.assertEqual(rejected.status, "rejected")
        self.assertEqual(rejected.reason, "Over budget")
        self.assertTrue(DomainEvent.all_objects.filter(company=self.company, event_type="approval.rejected").exists())
        with self.assertRaises(BusinessRuleError):
            approval_service.approve_request(rejected, self.manager)

    def test_self_approval_allowed_when_rule_permits(self):
        approval_service.configure_rule(
            self.company,
            "expense",
            branch=self.branch,
            self_approval_allowed=True,
            approver_permission="finance.create",
        )
        req = approval_service.submit_for_approval(self.company, "expense", "EXP-1", requested_by=self.manager, amount=Decimal("10"))
        approved = approval_service.approve_request(req, self.manager)
        self.assertEqual(approved.status, "approved")


class AuditRecordTests(FoundationTestCase):
    def test_record_audit_stores_details(self):
        warehouse = Warehouse.all_objects.create(company=self.company, name="Main", code="MAIN", branch=self.branch)
        log = ActivityLog.all_objects.filter(company=self.company).first()
        self.assertIsNone(log)
        from apps.audit.services import record_audit

        created = record_audit(
            user=self.manager,
            company=self.company,
            branch=self.branch,
            action="update",
            obj=warehouse,
            old_values={"name": "Old"},
            new_values={"name": "Main"},
            reason="Renamed",
            document_ref="WH-MAIN",
            idempotency_key="audit-key-1",
            metadata={"source": "test"},
        )
        self.assertEqual(created.old_values, {"name": "Old"})
        self.assertEqual(created.new_values, {"name": "Main"})
        self.assertEqual(created.reason, "Renamed")
        self.assertEqual(created.document_ref, "WH-MAIN")
        self.assertEqual(created.idempotency_key, "audit-key-1")
        self.assertEqual(created.branch, self.branch)
        self.assertEqual(created.content_object, warehouse)
        self.assertIsNotNone(created.transaction_id)

    def test_log_activity_compatibility(self):
        from apps.audit.services import log_activity

        log = log_activity(self.manager, self.company, "create", object_repr="Thing")
        self.assertEqual(log.action, "create")
        self.assertEqual(log.object_repr, "Thing")
        self.assertEqual(log.company, self.company)


class OutboxAndIdempotencyTests(FoundationTestCase):
    def test_emit_event_is_idempotent_by_key(self):
        first = event_service.emit_event("invoice.created", {"id": 1}, company=self.company, branch=self.branch, idempotency_key="evt-1")
        second = event_service.emit_event("invoice.created", {"id": 1}, company=self.company, branch=self.branch, idempotency_key="evt-1")
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(DomainEvent.all_objects.filter(event_type="invoice.created").count(), 1)

    def test_process_pending_events_marks_processed_or_failed(self):
        seen = []

        def handler(event):
            seen.append(event.pk)

        def broken(event):
            raise RuntimeError("boom")

        first = event_service.emit_event("ok.event", {"a": 1}, company=self.company, branch=self.branch)
        failed = event_service.emit_event("bad.event", {"b": 2}, company=self.company, branch=self.branch)
        processed = event_service.process_pending_events(handlers={"ok.event": handler, "bad.event": broken})
        self.assertEqual(seen, [first.pk])
        self.assertEqual(len(processed), 2)
        first.refresh_from_db()
        failed.refresh_from_db()
        self.assertEqual(first.status, "processed")
        self.assertIsNotNone(first.processed_at)
        self.assertEqual(failed.status, "failed")
        self.assertEqual(failed.attempts, 1)
        self.assertIn("boom", failed.last_error)

    def test_idempotent_helper_runs_once_and_replays_result(self):
        calls = []

        def operation(value):
            calls.append(value)
            return {"doubled": value * 2}

        first = event_service.idempotent(self.company, "payment", "idem-1", operation, 21)
        second = event_service.idempotent(self.company, "payment", "idem-1", operation, 21)
        self.assertEqual(first, {"doubled": 42})
        self.assertEqual(second, {"doubled": 42})
        self.assertEqual(calls, [21])
        key = IdempotencyKey.all_objects.get(company=self.company, scope="payment", key="idem-1")
        self.assertEqual(key.status, "completed")
        self.assertIsNotNone(key.completed_at)

    def test_pending_idempotency_key_blocks_duplicate_operation(self):
        event_service.acquire_idempotency_key(self.company, "payment", "idem-2")
        with self.assertRaises(BusinessRuleError):
            event_service.idempotent(self.company, "payment", "idem-2", lambda: {"ok": True})

    def test_failed_idempotent_operation_can_be_retried(self):
        def failing():
            raise ValueError("temporary")

        with self.assertRaises(ValueError):
            event_service.idempotent(self.company, "payment", "idem-3", failing)
        record = IdempotencyKey.all_objects.get(company=self.company, scope="payment", key="idem-3")
        self.assertEqual(record.status, "failed")
        result = event_service.idempotent(self.company, "payment", "idem-3", lambda: {"ok": True})
        self.assertEqual(result, {"ok": True})


class BranchScopeTests(FoundationTestCase):
    def test_scope_queryset_filters_models_with_branch_field(self):
        w1 = Warehouse.all_objects.create(company=self.company, name="Main", code="M", branch=self.branch)
        Warehouse.all_objects.create(company=self.company, name="East", code="E", branch=self.branch_two)
        scoped = branch_scope.scope_queryset(Warehouse.all_objects.filter(company=self.company), branch=self.branch)
        self.assertEqual(list(scoped), [w1])

    def test_scope_queryset_ignores_models_without_branch_field(self):
        qs = Branch.all_objects.filter(company=self.company)
        self.assertEqual(branch_scope.scope_queryset(qs, branch=self.branch).count(), 2)

    def test_user_branch_access(self):
        self.assertTrue(branch_scope.user_can_access_branch(self.requester, self.branch))
        self.assertFalse(branch_scope.user_can_access_branch(self.requester, self.branch_two))
        self.assertTrue(branch_scope.user_can_access_branch(self.manager, self.branch_two))
        no_branch_user = User.objects.create_user(
            email="nobranch@foundations.test",
            password="Str0ngPass!234",
            first_name="NoBranch",
            company=self.company,
            role=Role.get_default("employee"),
        )
        self.assertTrue(branch_scope.user_can_access_branch(no_branch_user, self.branch))
        other_branch = Branch.all_objects.create(company=self.other_company, name="Other", code="OTH")
        self.assertFalse(branch_scope.user_can_access_branch(no_branch_user, other_branch))

    def test_middleware_binds_branch_context_for_regular_user(self):
        request = RequestFactory().get("/")
        request.user = self.requester
        observed = {}

        def view(req):
            observed["request_branch"] = req.branch
            observed["context_branch"] = get_current_branch()
            return "ok"

        result = TenantMiddleware(view)(request)
        self.assertEqual(result, "ok")
        self.assertEqual(observed["request_branch"], self.branch)
        self.assertEqual(observed["context_branch"], self.branch)
        self.assertIsNone(get_current_branch())

    def test_current_branch_context_can_be_set_and_reset(self):
        token = set_current_branch(self.branch)
        try:
            self.assertEqual(branch_scope.current_branch(), self.branch)
        finally:
            reset_current_branch(token)
        self.assertIsNone(branch_scope.current_branch())


class FoundationsAPITests(FoundationTestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.approver = User.objects.create_user(
            email="api-approver@foundations.test",
            password="Str0ngPass!234",
            first_name="Approver",
            company=self.company,
            branch=self.branch,
            role=Role.get_default("administrator"),
        )

    def test_admin_manages_numbering_rules_and_branch_is_company_scoped(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            "/api/v1/document-numbering-rules/",
            {"document_type": "sales_invoice", "prefix": "INV", "padding": 4, "branch": self.branch.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["prefix"], "INV")

        other_company = Company.objects.create(name="Foreign Co")
        foreign_branch = Branch.all_objects.create(company=other_company, name="Foreign", code="FOR")
        bad = self.client.post(
            "/api/v1/document-numbering-rules/",
            {"document_type": "quotation", "prefix": "Q", "branch": foreign_branch.pk},
            format="json",
        )
        self.assertEqual(bad.status_code, 400)

    def test_non_admin_cannot_manage_approval_rules(self):
        self.client.force_authenticate(self.requester)
        response = self.client.post(
            "/api/v1/approvals/rules/",
            {"document_type": "purchase_order", "approver_permission": "procurement.update"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_approval_inbox_flow_and_permissions(self):
        self.client.force_authenticate(self.manager)
        rule_response = self.client.post(
            "/api/v1/approvals/rules/",
            {"document_type": "purchase_order", "branch": self.branch.pk, "approver_permission": "procurement.update"},
            format="json",
        )
        self.assertEqual(rule_response.status_code, 201, rule_response.content)
        req = approval_service.submit_for_approval(
            self.company, "purchase_order", "PO-77", requested_by=self.requester, amount=Decimal("100")
        )

        # Requester can see their own request but cannot approve it.
        self.client.force_authenticate(self.requester)
        listing = self.client.get("/api/v1/approvals/requests/")
        self.assertEqual(listing.status_code, 200)
        ids = [row["id"] for row in listing.json()["results"]]
        self.assertIn(req.pk, ids)
        forbidden = self.client.post(f"/api/v1/approvals/requests/{req.pk}/approve/", {}, format="json")
        self.assertEqual(forbidden.status_code, 400)

        # Approver sees pending request and approves it.
        self.client.force_authenticate(self.approver)
        inbox = self.client.get("/api/v1/approvals/requests/?status=pending")
        self.assertIn(req.pk, [row["id"] for row in inbox.json()["results"]])
        approved = self.client.post(f"/api/v1/approvals/requests/{req.pk}/approve/", {"comment": "Looks good"}, format="json")
        self.assertEqual(approved.status_code, 200, approved.content)
        data = approved.json()
        self.assertEqual(data["status"], "approved")
        self.assertEqual(data["decided_by"], self.approver.pk)
        self.assertEqual([a["action"] for a in data["actions"]], ["submit", "approve"])

    def test_only_owner_or_admin_can_cancel(self):
        outsider = User.objects.create_user(
            email="outsider@foundations.test",
            password="Str0ngPass!234",
            first_name="Outsider",
            company=self.company,
            branch=self.branch,
            role=Role.get_default("employee"),
        )
        req = approval_service.submit_for_approval(
            self.company, "expense", "EXP-9", requested_by=self.requester, amount=Decimal("20")
        )
        self.client.force_authenticate(outsider)
        denied = self.client.post(f"/api/v1/approvals/requests/{req.pk}/cancel/", {}, format="json")
        self.assertIn(denied.status_code, (403, 404))
        self.client.force_authenticate(self.requester)
        cancelled = self.client.post(f"/api/v1/approvals/requests/{req.pk}/cancel/", {}, format="json")
        self.assertEqual(cancelled.status_code, 200, cancelled.content)
        self.assertEqual(cancelled.json()["status"], "cancelled")

    def test_other_tenant_cannot_see_approval_requests(self):
        req = approval_service.submit_for_approval(
            self.company, "purchase_order", "PO-88", requested_by=self.requester, amount=Decimal("100")
        )
        foreign_user = User.objects.create_user(
            email="foreign@foundations.test",
            password="Str0ngPass!234",
            first_name="Foreign",
            company=self.other_company,
            role=Role.get_default("administrator"),
        )
        self.client.force_authenticate(foreign_user)
        listing = self.client.get("/api/v1/approvals/requests/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["results"], [])
        detail = self.client.get(f"/api/v1/approvals/requests/{req.pk}/")
        self.assertEqual(detail.status_code, 404)
