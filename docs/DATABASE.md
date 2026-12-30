# Database

The schema is defined by Django models and migrations (`apps/<app>/migrations/`). The full DDL for SQLite/PostgreSQL-style SQL is generated into [`schema.sql`](schema.sql) with `manage.py sqlmigrate` (145 tables, 1429 lines at the time of writing). A Mermaid entity diagram is in [`er_diagram.mmd`](er_diagram.mmd).

## Tenancy model

- `company.Company` is the tenant root. It has `name`, `legal_name`, contact fields, `currency`, `tax_id`, logo, `primary_color`, `fiscal_year_start_month`, `is_active`, `created_at`, `updated_at`. A creator reference (`created_by`) is stored as an integer reference in `Company` to avoid a circular foreign key with `accounts.User`.
- Every business model inherits `core.models.TenantModel`: `company` FK (indexed, cascade), `created_at`, `updated_at` and nullable `created_by` / `updated_by` FKs to `accounts.User`. A database-level composite index on `(company, ...)` exists for common lookups in the largest tables.
- `core.managers.TenantManager` filters by the contextvar `current_company` (set by `TenantMiddleware`); `all_objects` is the unfiltered manager used by services, API queries and tests.
- `accounts.User.company` and `accounts.User.branch` are foreign keys added in migration `accounts.0002` to break the `accounts <-> company` migration cycle.

## Main entities and relationships

- **accounts**: `Role` (name, slug, permissions JSON, is_system) 1—* `User` (email login, company, branch, role, theme, timezone, flags, encrypted `totp_secret`, lockout counters). `LoginAttempt` (email, user?, success, reason, IP, UA) and `UserDevice` (device id, name, UA, IP, active, last_active) are audit/security tables.
- **company**: `Company` 1—* `Branch`, `FiscalYear`. `provision_company()` creates Branch HQ, current FiscalYear, Warehouse `WH-001`, the standard chart of accounts and `SiteSetting`.
- **hr**: Department, Designation, Employee (employee_number, basic_salary, status...), Attendance, LeaveType, LeaveRequest (with `days` property), Holiday, Shift, PayrollComponent, EmployeeLoan (balance), TrainingRecord, PerformanceReview, JobOpening, Applicant, Promotion, Transfer, EmployeeDocument.
- **payroll**: SalaryStructure (company default or per employee; allowances, rates), TaxBracket (min/max/rate), Payslip (period, gross, tax, pension, loan, deductions, net, status, journal_entry) 1—* PayslipLine, Bonus, OvertimeRecord.
- **customers / crm / suppliers**: Customer (payment_terms_days, credit_limit) with CustomerContact, CustomerNote; Lead, Opportunity (stage, amount), Contact, FollowUp, Campaign, CrmTask, CrmNote, EmailTracking (token, opened_at); Supplier (payment_terms_days, rating) with SupplierContact. CRM conversion links leads/customers and pipeline sums by stage.
- **warehouse / inventory**: Warehouse (code, is_default) 1—* StockItem (product, warehouse, batch_number, expiry_date, quantity, unit_cost) and StockMove (move_type in/out/sale/customer_return/purchase_return/transfer/transfer_out/transfer_in/adjustment/damaged/manufacturing_consumption/manufacturing_output, quantity, unit_cost, reference, reason; history is read-only). StockTransfer statuses: draft, in_transit, completed, cancelled. ProductCategory, Product (sku, barcode `BC-<sku>`, cost_price, sale_price, reorder_level, tax_rate, product_type goods/service), StockTransfer 1—* StockTransferItem. Stock valuation is sum(quantity × unit_cost); issue is FEFO.
- **procurement**: RFQ 1—* RFQItem; PurchaseOrder (supplier, warehouse, status, subtotal, tax, total; `paid_amount`/`balance_due` properties) 1—* PurchaseOrderItem (quantity, received_quantity, `pending_quantity`), 1—* GoodsReceivedNote (journal_entry) 1—* GRNItem, 1—* VendorPayment (journal_entry); SupplierRating (quality, delivery, price, `score`). `recalculate_rating()` on Supplier averages the three scores.
- **accounting**: Account (code, name, account_type asset/liability/equity/income/expense, is_active), JournalEntry (number, date, description, reference, source, status draft/posted, created_by) 1—* JournalLine (account, debit, credit, description), Budget (account, period, amount). `create_journal()` rejects unbalanced entries; posting sets status `posted`. Reports: trial balance, P&L, balance sheet, cash flow, budget vs actual.
- **sales**: Quotation 1—* QuotationItem → SalesOrder 1—* SalesOrderItem → SalesInvoice 1—* SalesInvoiceItem. Invoice holds subtotal, discount_amount, tax_amount, total, amount_paid, `balance_due`, journal_entry, status (draft/posted/partial/paid/overdue/cancelled). CustomerPayment (invoice?, customer, amount, method, journal_entry), CreditNote 1—* CreditNoteItem (invoice?, restock). Line totals: qty × price − discount% + tax%.
- **pos**: PosSession (cashier, warehouse, opening_float, expected_cash, closing_cash, status) 1—* PosOrder (invoice, totals, payment_method, tendered, change) 1—* PosOrderItem.
- **finance**: BankAccount, BankReconciliation (statement balance, system balance, difference, status), ExpenseClaim (items/totals, status, journal_entry).
- **projects**: Project (code, customer, budget, status, progress) 1—* Milestone, ProjectTask (assigned_to, status todo/in_progress/review/done, priority, dates, progress), TimeEntry (user, employee, hours, billable), ProjectExpense, ProjectComment.
- **helpdesk**: TicketCategory, SlaPolicy (response/resolution hours), Ticket (number, requester, category, priority, status, assigned_to, sla, due_at, resolved_at, attachment) 1—* TicketReply (author, body, is_internal, attachment).
- **assets**: AssetCategory, Asset (asset_code, purchase_cost, salvage_value, useful_life_years, accumulated_depreciation, `book_value`, status, assigned_to) 1—* AssetAssignment, AssetMaintenance (cost, status, journal_entry), AssetHistory.
- **fleet**: Vehicle (plate_number, odometer, status), Driver, FuelLog (liters, unit_cost, total_cost rounded half-up), VehicleMaintenance, Trip (start/end odometer, distance, status; completion updates vehicle odometer).
- **visitors**: Visitor 1—* Visit (host, purpose, scheduled_start/end, check_in, check_out, pass_code UUID, status, host_notified).
- **documents**: DocumentCategory 1—* Document (title, file, file_type, file_size, checksum, version, owner, visibility company/roles/private, allowed_roles M2M, folder, tags) 1—* DocumentVersion.
- **notifications**: Notification (recipient, title, message, level, category, action_url, is_read, read_at), NotificationPreference (OneToOne user, enabled flags) and NotificationLog (channel, status, provider message, metadata).
- **messaging**: ChatRoom (name, room_type direct/group, members M2M through RoomMembership) 1—* RoomMembership (role), Message (sender, body, attachment, edited_at) 1—* MessageRead (user, read_at).
- **calendar**: Event (title, event_type, start, end, all_day, location, attendees M2M, reminder_minutes) — calendar feed merges events with HR holidays, approved leave and project task due dates.
- **reports**: ReportSchedule (name, report_type, fmt, frequency, recipients, is_active, last_run, next_run).
- **audit**: ActivityLog (user?, action, method, path, object_repr, ip_address, user_agent, metadata JSON).
- **siteconfig**: SiteSetting (site_name, primary_color, default_theme, enable_ai, enable_registration, ...) one per company.
- **integrations**: Integration (provider, category, encrypted `credentials`, is_active, status), WebhookEndpoint (url, encrypted `secret`, events, is_active, last_triggered_at), IntegrationLog (action, status, message).
- **Django built-ins**: auth/groups/permissions, sessions, contenttypes, admin log, `token_blacklist` (JWT rotation), `django_celery_beat` (periodic tasks) and `django_celery_results` (task results).

## Constraints and indexes

- Unique per company: document numbers (invoice, quotation, order, PO, GRN, payslip, journal entry, ticket, ...), warehouse codes, product SKU, employee number, and `(company, room, user)` / `(company, message, user)` in messaging.
- `UniqueConstraint` and indexes are declared in model `Meta`; see the migrations.
- Nullable FKs use `SET_NULL` for audit references and optional links; financial documents use `PROTECT` where deletion must be blocked.

## Migrations

- `accounts.0001` creates Role, User (without company/branch), LoginAttempt, UserDevice.
- `company.0001` creates Company/Branch/FiscalYear (references accounts.0001 for `created_by`).
- `accounts.0002` adds `User.company` and `User.branch`.
- Every other business app has a single `0001_initial` depending on accounts/company and its domain dependencies.
- `config/settings/test.py` runs with migrations applied normally (no `--nomigrations`). The suite creates an in-memory SQLite database.

Regenerate SQL after model changes:

```bash
python manage.py makemigrations <app labels...>
python manage.py sqlmigrate <app> <migration> > /tmp/part.sql
```
