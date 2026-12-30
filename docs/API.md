# API reference

Base URL: `/api/v1/`. Interactive docs: `/api/docs/` (Swagger UI), `/api/redoc/` (ReDoc). OpenAPI schema: `/api/schema/` (no auth required).

## Authentication

Two schemes work on every endpoint:

- **JWT**: send `Authorization: Bearer <access>`. Access tokens live 30 minutes (`JWT_ACCESS_MINUTES`), refresh tokens 7 days (`JWT_REFRESH_DAYS`) and rotate with blacklist.
- **Session**: the web login cookie (used by the UI).

### Auth endpoints

| Method | Path | Description |
| --- | --- | --- |
| POST | `auth/register/` | Register company + Administrator: `{email, password, first_name, last_name, company_name, remember_me?}` → `{user, access, refresh}` |
| POST | `auth/login/` | `{email, password, remember_me?, captcha_token?, captcha_answer?}` → JWT pair. `401` with `captcha_required`/`captcha` after repeated failures; `423` when locked; `202` with `{two_factor_required, challenge}` when 2FA is on |
| POST | `auth/token/` | Alias of `auth/login/` for standard OAuth-style password grant bodies |
| POST | `auth/token/refresh/` | `{refresh}` → new access + rotated refresh |
| POST | `auth/logout/` | `{refresh}` → blacklists the refresh token |
| POST | `auth/2fa/login/` | `{challenge, code, remember_me?}` → JWT pair |
| GET | `auth/2fa/setup/` | Current TOTP secret, otpauth URI and QR data URI |
| POST | `auth/2fa/setup/` | `{code}` enables 2FA; DELETE `{password}` disables it |
| GET/PATCH | `auth/me/` | Current user profile |
| POST | `auth/password/change/` | `{old_password, new_password}` |
| POST | `auth/password/reset/` | `{email}` sends reset email |
| POST | `auth/password/reset/confirm/` | `{uid, token, new_password}` |
| POST | `auth/email/verify/` | `{uid, token}` |
| GET | `auth/login-history/` | Login attempts of the current user |
| GET/DELETE | `auth/sessions/` | List sessions, or DELETE `{session_key}` |
| GET/POST/PATCH/DELETE | `accounts/users/`, `accounts/roles/` | Team members and roles (`accounts.*` permissions) |
| GET/DELETE | `accounts/devices/` | Devices of the current user (DELETE revokes) |

## Conventions

- **Tenant scope**: regular users only see and write records of their own company. Superusers must send `X-Company-ID: <company id>` (or set `active_company_id` in the session); otherwise no tenant records are visible and creates fail with `400`.
- **Pagination**: list responses are `{count, next, previous, results}`; `page` and `page_size` query parameters (default 25, `apps.core.pagination.StandardPagination`).
- **Filtering/search/ordering**: `?search=`, `?ordering=field|-field`, and model specific filters (for example `?status=posted`, `?is_active=true`).
- **Permissions**: role permission codenames `<app>.<view|create|update|delete>`. Missing permission → `403 {"detail": "..."}`. Unauthenticated → `401`.
- **Errors**: validation errors use DRF field maps; business rule errors return `400 {"detail": "..."}`; unknown or foreign-company object → `404`.
- **Audit**: API create/update/delete actions write rows to the activity log.
- **Throttling**: `60/min` anonymous, `600/min` authenticated users (configurable in `REST_FRAMEWORK`).

## Module endpoints

Every model has a full CRUD viewset under its app prefix. Main registrations:

| Area | Endpoints (under `/api/v1/`) |
| --- | --- |
| Company | `companies/`, `branches/`, `fiscal-years/`; `company/profile/` |
| Site config | `site-settings/` |
| Audit | `audit/activity/` (read-only) |
| HR | `hr/departments/`, `hr/designations/`, `hr/employees/`, `hr/attendance/`, `hr/leave-types/`, `hr/leave-requests/`, `hr/holidays/`, `hr/shifts/`, `hr/payroll-components/`, `hr/loans/`, `hr/training/`, `hr/appraisals/`, `hr/job-openings/`, `hr/applicants/`, `hr/promotions/`, `hr/transfers/`, `hr/employee-documents/` |
| Payroll | `payroll/salary-structures/`, `payroll/tax-brackets/`, `payroll/payslips/` (actions `generate`, `approve`, `pay`, `pdf`), `payroll/bonuses/`, `payroll/overtime/`, `payroll/bank-transfer-file/`, `payroll/summary/` |
| CRM | `crm/leads/` (`convert`), `crm/opportunities/` (`win`, `lose`), `crm/contacts/`, `crm/campaigns/`, `crm/follow-ups/`, `crm/tasks/`, `crm/notes/`, `crm/emails/` (`send`), `crm/pipeline/`, `crm/dashboard/` |
| Customers / Suppliers | `customers/`, `customers/contacts/`, `customers/notes/`; `suppliers/`, `suppliers/contacts/` |
| Inventory / Warehouse | `inventory/categories/`, `inventory/products/`, `inventory/stock-items/`, `inventory/stock-moves/` (`receive`, `issue`), `inventory/stock-transfers/` (`complete`, `dispatch`, `receive`), `inventory/low-stock/`, `inventory/valuation/`; `warehouses/` |
| Procurement | `procurement/rfqs/`, `procurement/purchase-orders/` (`approve`, `receive`), `procurement/grns/`, `procurement/vendor-payments/` (`post`), `procurement/supplier-ratings/`, `procurement/summary/` |
| Accounting | `accounting/accounts/`, `accounting/journal-entries/` (`post`), `accounting/budgets/` (`variance`), `accounting/reports/trial-balance/`, `accounting/reports/profit-loss/`, `accounting/reports/balance-sheet/`, `accounting/reports/cash-flow/` |
| Finance | `finance/bank-accounts/`, `finance/reconciliations/` (`reconcile`), `finance/expense-claims/` (`approve`, `reject`, `pay`) |
| Sales | `sales/quotations/` (`convert`), `sales/orders/` (`confirm`, `invoice`), `sales/invoices/` (`post`, `items`, `pdf`), `sales/credit-notes/` (`post`), `sales/payments/` (`post`) |
| POS | `pos/sessions/` (`open`, `close`), `pos/orders/` (`checkout`) |
| Projects | `projects/projects/` (`summary`, `kanban`, `gantt`), `projects/milestones/`, `projects/tasks/`, `projects/time-entries/`, `projects/expenses/`, `projects/comments/` |
| Helpdesk | `helpdesk/categories/`, `helpdesk/sla-policies/`, `helpdesk/tickets/` (`reply`, `resolve`, `reopen`), `helpdesk/replies/` |
| Assets | `assets/categories/`, `assets/assets/` (`assign`, `return`, `depreciate`, `maintenance`), `assets/assignments/`, `assets/maintenance/`, `assets/history/` |
| Fleet | `fleet/vehicles/`, `fleet/drivers/`, `fleet/fuel-logs/`, `fleet/maintenance/`, `fleet/trips/` (`complete`), `fleet/summary/` |
| Visitors | `visitors/visitors/`, `visitors/visits/` (`check-in`, `check-out`, `qr`) |
| Documents | `documents/` (`download`, `new-version`, `bulk-upload`), `documents/categories/` |
| Notifications | `notifications/` (`read`, `read-all`), `notifications/preferences/`, `notifications/logs/`, `notifications/send/` |
| Messaging | `messaging/rooms/` (`direct`, `messages`, `read`, `add-member`), `messaging/messages/` |
| Calendar | `calendar/events/`, `calendar/feed/?start=YYYY-MM-DD&end=YYYY-MM-DD` |
| Reports | `reports/schedules/` (`run`), `reports/types/`, `reports/preview/<type>/`, `reports/export/<type>/?format=pdf\|excel\|csv` |
| Analytics / AI | `analytics/overview/`, `analytics/sales-forecast/?periods=3`, `analytics/inventory-forecast/`, `analytics/expense-analysis/`, `analytics/hr/`, `analytics/insights/`, `analytics/ai/chat/` (POST `{question}`), `analytics/ai/search/?q=`, `analytics/ai/summary/<report_type>/` |
| Integrations | `integrations/` (`test`), `integrations/webhooks/` (`test`), `integrations/logs/` (read-only) |

Exact paths and request/response schemas are in the generated OpenAPI document: open `/api/docs/` or fetch `/api/schema/`.

## Examples

Login and list customers:

```bash
curl -s -X POST https://erp.example.com/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"Str0ngPass!234"}'

curl -s https://erp.example.com/api/v1/customers/ \
  -H "Authorization: Bearer <access_token>"
```

Create and post an invoice:

```bash
curl -s -X POST https://erp.example.com/api/v1/sales/invoices/ \
  -H "Authorization: Bearer <access_token>" -H "Content-Type: application/json" \
  -d '{"customer": 1, "warehouse": 1, "invoice_date": "2026-12-25", "items": [{"product": 1, "description": "Widget", "quantity": 2, "unit_price": "25.00", "tax_rate": "10.00"}]}'

curl -s -X POST https://erp.example.com/api/v1/sales/invoices/<id>/post/ \
  -H "Authorization: Bearer <access_token>"
```

Ask the assistant:

```bash
curl -s -X POST https://erp.example.com/api/v1/analytics/ai/chat/ \
  -H "Authorization: Bearer <access_token>" -H "Content-Type: application/json" \
  -d '{"question":"Forecast sales for the next 3 months"}'
```

## Shared foundations: approvals and document numbering

These endpoints use the shared approval engine (`apps.core.approval_service`) and document numbering engine (`apps.core.document_service`).

| Method | Path | Description |
| --- | --- | --- |
| GET/POST/PATCH/DELETE | `document-numbering-rules/` | Configure per-company or per-branch numbering: `document_type`, `branch?`, `prefix`, `suffix`, `padding` (1-12), `next_number`, `reset_period` (`none`, `yearly`, `monthly`). Needs `siteconfig.view` to read and `siteconfig.update` to write. |
| GET/POST/PATCH/DELETE | `approvals/rules/` | Configure approval rules per `document_type` and optional `branch`: amount band (`min_amount`, `max_amount`), `requires_approval`, `approver_role?`, `approver_permission`, `self_approval_allowed`. Needs `siteconfig.view` to read and `siteconfig.update` to write. |
| GET | `approvals/requests/` | Approval inbox. Administrators see all company requests; other users see requests they submitted or decided, plus pending requests whose active rule they can approve. Filters: `status`, `document_type`, `branch`, `requested_by`. |
| POST | `approvals/requests/<id>/approve/` | Approve a pending request. The service blocks self-approval unless the matching rule allows it and enforces `approver_role` / `approver_permission`. Optional body: `{comment}`. |
| POST | `approvals/requests/<id>/reject/` | Reject a pending request with the same checks. Optional body: `{comment}` or `{reason}`. |
| POST | `approvals/requests/<id>/cancel/` | Cancel a pending request. Allowed for the requester or an administrator. |

All rules and requests are scoped to the current company; branches from another company are rejected with `400`. Approval decisions are idempotent per request state and emit outbox events (`approval.requested`, `approval.approved`, `approval.rejected`).

## Shared engines: payments and inventory

The payment engine (`apps.core.payment_engine`) and inventory engine (`apps.core.inventory_engine`) are shared service layers used by sales, POS, procurement and billing.

- **Payment engine**: `initiate_payment`, `record_payment`, `verify_payment`, `fail_payment`, `cancel_payment`, `allocate_payment`, `refund_payment`, `reconcile_payment`, `reconcile_statement`, `register_payment_provider` and `payment_methods`. Payments start as `pending`; ledger postings, invoice allocations and subscription activation happen only when a payment is verified. Duplicate source records and repeated idempotency keys cannot post twice. Verified payments are audited, emit domain events (`payment.verified`, `payment.failed`, `payment.cancelled`, `payment.allocated`, `payment.refunded`, `payment.reconciled`), and refunds create reversing journal entries.
- **Inventory engine**: `receive_stock`, `issue_stock`, `transfer_stock`, `complete_stock_transfer`, `adjust_stock`, `set_stock_level`, `reserve_stock`, `release_reservation`, `fulfill_reservation`, `expire_reservations`, `available_stock`, `reserved_stock`, `stock_on_hand`, `stock_valuation` and `warehouse_balances`. Receipts use weighted-average cost per batch; issues consume FEFO by default or FIFO on request and store the actual cost on the movement. Every movement records product, quantity, source/destination warehouse, type, reference, reason, user, timestamp and cost, and emits `inventory.stock_moved`. Movement types: `in`, `out`, `sale`, `customer_return`, `purchase_return`, `transfer`, `transfer_out`, `transfer_in`, `adjustment`, `damaged`, `manufacturing_consumption`, `manufacturing_output`. If no reason is given, a default reason for the type is stored. Movement history cannot be changed or deleted; a correction is a new `adjustment` movement. Transfers: `dispatch_stock_transfer` moves stock out of the source as `transfer_out` and sets the status to `in_transit`; `receive_stock_transfer` adds it to the destination as `transfer_in` at the dispatch cost and sets the status to `completed`. `complete_stock_transfer` does both in one step.

## Webhooks (outbound)

Register a `WebhookEndpoint` with a secret, a URL and optional comma-separated `events` (empty = all). Events are delivered as HTTP POST with JSON body `{event, sent_at, data}` and headers:

- `X-ERP-Event: <event>` (for example `invoice.posted`, `ping`)
- `X-ERP-Signature: sha256=<hex HMAC-SHA256 of the raw body using the endpoint secret>`

Verify signatures with a constant-time comparison (`apps.integrations.services.verify_signature`). Each attempt is stored in `IntegrationLog` (`status`, `message` = HTTP status or error).

## WebSocket endpoints

- `/ws/notifications/`: authenticated user socket; receives `{"type": "notification", "title", "body", ...}` events.
- `/ws/chat/<room_id>/`: room members only; send `{"type": "message", "body": "..."}`, `{"type": "typing", "is_typing": true}` or `{"type": "read"}`. Incoming payloads include `{"type": "message", "message": {...}}`, `typing` and `read` events.

WebSockets use the session cookie for authentication (same origin).
