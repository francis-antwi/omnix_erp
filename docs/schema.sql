-- Omnix generated SQL schema (from Django migrations)
-- Generated: 2026-12-26T00:46:02Z

-- Migration: accounts.0001_initial
BEGIN;
--
-- Create model Role
--
CREATE TABLE "accounts_role" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(80) NOT NULL UNIQUE, "slug" varchar(80) NOT NULL UNIQUE, "description" text NOT NULL, "permissions" text NOT NULL CHECK ((JSON_VALID("permissions") OR "permissions" IS NULL)), "is_system" bool NOT NULL);
--
-- Create model User
--
CREATE TABLE "accounts_user" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "password" varchar(128) NOT NULL, "last_login" datetime NULL, "is_superuser" bool NOT NULL, "email" varchar(254) NOT NULL UNIQUE, "first_name" varchar(80) NOT NULL, "last_name" varchar(80) NOT NULL, "phone" varchar(30) NOT NULL, "avatar" varchar(100) NULL, "theme" varchar(10) NOT NULL, "timezone" varchar(64) NOT NULL, "email_verified" bool NOT NULL, "two_factor_enabled" bool NOT NULL, "totp_secret" text NOT NULL, "must_change_password" bool NOT NULL, "failed_login_count" integer unsigned NOT NULL CHECK ("failed_login_count" >= 0), "locked_until" datetime NULL, "is_active" bool NOT NULL, "is_staff" bool NOT NULL, "date_joined" datetime NOT NULL, "role_id" bigint NULL REFERENCES "accounts_role" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE "accounts_user_groups" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "group_id" integer NOT NULL REFERENCES "auth_group" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE "accounts_user_user_permissions" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "permission_id" integer NOT NULL REFERENCES "auth_permission" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model LoginAttempt
--
CREATE TABLE "accounts_loginattempt" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "email" varchar(254) NOT NULL, "ip_address" char(39) NULL, "user_agent" varchar(300) NOT NULL, "success" bool NOT NULL, "reason" varchar(120) NOT NULL, "created_at" datetime NOT NULL, "user_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model UserDevice
--
CREATE TABLE "accounts_userdevice" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "device_id" varchar(64) NOT NULL UNIQUE, "name" varchar(120) NOT NULL, "user_agent" varchar(300) NOT NULL, "ip_address" char(39) NULL, "is_active" bool NOT NULL, "last_active" datetime NOT NULL, "created_at" datetime NOT NULL, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "accounts_role_created_at_b371308a" ON "accounts_role" ("created_at");
CREATE INDEX "accounts_user_role_id_a6dd19b0" ON "accounts_user" ("role_id");
CREATE UNIQUE INDEX "accounts_user_groups_user_id_group_id_59c0b32f_uniq" ON "accounts_user_groups" ("user_id", "group_id");
CREATE INDEX "accounts_user_groups_user_id_52b62117" ON "accounts_user_groups" ("user_id");
CREATE INDEX "accounts_user_groups_group_id_bd11a704" ON "accounts_user_groups" ("group_id");
CREATE UNIQUE INDEX "accounts_user_user_permissions_user_id_permission_id_2ab516c2_uniq" ON "accounts_user_user_permissions" ("user_id", "permission_id");
CREATE INDEX "accounts_user_user_permissions_user_id_e4f0a161" ON "accounts_user_user_permissions" ("user_id");
CREATE INDEX "accounts_user_user_permissions_permission_id_113bb443" ON "accounts_user_user_permissions" ("permission_id");
CREATE INDEX "accounts_loginattempt_email_86be5ba6" ON "accounts_loginattempt" ("email");
CREATE INDEX "accounts_loginattempt_created_at_05e871bc" ON "accounts_loginattempt" ("created_at");
CREATE INDEX "accounts_loginattempt_user_id_82a41308" ON "accounts_loginattempt" ("user_id");
CREATE INDEX "accounts_userdevice_user_id_2e91dbfd" ON "accounts_userdevice" ("user_id");
COMMIT;
-- Migration: accounts.0002_user_branch_user_company
BEGIN;
--
-- Add field branch to user
--
ALTER TABLE "accounts_user" ADD COLUMN "branch_id" bigint NULL REFERENCES "company_branch" ("id") DEFERRABLE INITIALLY DEFERRED;
--
-- Add field company to user
--
ALTER TABLE "accounts_user" ADD COLUMN "company_id" bigint NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX "accounts_user_branch_id_38ec6caf" ON "accounts_user" ("branch_id");
CREATE INDEX "accounts_user_company_id_bc91fe74" ON "accounts_user" ("company_id");
COMMIT;
-- Migration: company.0001_initial
BEGIN;
--
-- Create model Company
--
CREATE TABLE "company_company" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(150) NOT NULL, "slug" varchar(170) NOT NULL UNIQUE, "legal_name" varchar(200) NOT NULL, "email" varchar(254) NOT NULL, "phone" varchar(30) NOT NULL, "website" varchar(200) NOT NULL, "address" text NOT NULL, "city" varchar(100) NOT NULL, "state" varchar(100) NOT NULL, "country" varchar(100) NOT NULL, "currency" varchar(3) NOT NULL, "tax_id" varchar(50) NOT NULL, "logo" varchar(100) NULL, "primary_color" varchar(7) NOT NULL, "fiscal_year_start_month" smallint unsigned NOT NULL CHECK ("fiscal_year_start_month" >= 0), "is_active" bool NOT NULL, "notes" text NOT NULL);
--
-- Create model Branch
--
CREATE TABLE "company_branch" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(150) NOT NULL, "code" varchar(30) NOT NULL, "address" text NOT NULL, "city" varchar(100) NOT NULL, "phone" varchar(30) NOT NULL, "email" varchar(254) NOT NULL, "manager_name" varchar(150) NOT NULL, "is_head_office" bool NOT NULL, "is_active" bool NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_branch_code_per_company" UNIQUE ("company_id", "code"));
--
-- Create model FiscalYear
--
CREATE TABLE "company_fiscalyear" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(60) NOT NULL, "start_date" date NOT NULL, "end_date" date NOT NULL, "is_closed" bool NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_fiscal_year_per_company" UNIQUE ("company_id", "name"));
CREATE INDEX "company_company_created_at_00a81a6e" ON "company_company" ("created_at");
CREATE INDEX "company_branch_created_at_199aa985" ON "company_branch" ("created_at");
CREATE INDEX "company_branch_created_by_id_4efed995" ON "company_branch" ("created_by_id");
CREATE INDEX "company_branch_company_id_80c2a051" ON "company_branch" ("company_id");
CREATE INDEX "company_fiscalyear_created_at_c96fb85c" ON "company_fiscalyear" ("created_at");
CREATE INDEX "company_fiscalyear_company_id_9b465f01" ON "company_fiscalyear" ("company_id");
CREATE INDEX "company_fiscalyear_created_by_id_bcb7de9e" ON "company_fiscalyear" ("created_by_id");
COMMIT;
-- Migration: siteconfig.0001_initial
BEGIN;
--
-- Create model SiteSetting
--
CREATE TABLE "siteconfig_sitesetting" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "site_name" varchar(150) NOT NULL, "tagline" varchar(200) NOT NULL, "logo" varchar(100) NULL, "favicon" varchar(100) NULL, "primary_color" varchar(7) NOT NULL, "accent_color" varchar(7) NOT NULL, "default_theme" varchar(10) NOT NULL, "footer_text" varchar(200) NOT NULL, "date_format" varchar(20) NOT NULL, "enable_registration" bool NOT NULL, "enable_ai" bool NOT NULL, "enable_sms" bool NOT NULL, "enable_whatsapp" bool NOT NULL, "enable_push" bool NOT NULL, "company_id" bigint NOT NULL UNIQUE REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "siteconfig_sitesetting_created_at_3b6779cd" ON "siteconfig_sitesetting" ("created_at");
CREATE INDEX "siteconfig_sitesetting_created_by_id_fd2bca22" ON "siteconfig_sitesetting" ("created_by_id");
COMMIT;
-- Migration: audit.0001_initial
BEGIN;
--
-- Create model ActivityLog
--
CREATE TABLE "audit_activitylog" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "action" varchar(20) NOT NULL, "method" varchar(10) NOT NULL, "path" varchar(300) NOT NULL, "object_repr" varchar(200) NOT NULL, "status_code" smallint unsigned NULL CHECK ("status_code" >= 0), "ip_address" char(39) NULL, "user_agent" varchar(300) NOT NULL, "metadata" text NOT NULL CHECK ((JSON_VALID("metadata") OR "metadata" IS NULL)), "created_at" datetime NOT NULL, "company_id" bigint NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "audit_activitylog_created_at_302c2837" ON "audit_activitylog" ("created_at");
CREATE INDEX "audit_activitylog_company_id_b47653d8" ON "audit_activitylog" ("company_id");
CREATE INDEX "audit_activitylog_user_id_3cff121f" ON "audit_activitylog" ("user_id");
COMMIT;
-- Migration: hr.0001_initial
BEGIN;
--
-- Create model Department
--
CREATE TABLE "hr_department" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "code" varchar(30) NOT NULL, "manager_name" varchar(150) NOT NULL, "description" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Designation
--
CREATE TABLE "hr_designation" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "grade" varchar(30) NOT NULL, "description" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "department_id" bigint NULL REFERENCES "hr_department" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Employee
--
CREATE TABLE "hr_employee" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "employee_number" varchar(30) NOT NULL, "first_name" varchar(80) NOT NULL, "last_name" varchar(80) NOT NULL, "email" varchar(254) NOT NULL, "phone" varchar(30) NOT NULL, "gender" varchar(10) NOT NULL, "date_of_birth" date NULL, "hire_date" date NOT NULL, "manager_name" varchar(150) NOT NULL, "employment_type" varchar(20) NOT NULL, "status" varchar(20) NOT NULL, "basic_salary" decimal NOT NULL, "bank_name" varchar(120) NOT NULL, "bank_account" varchar(60) NOT NULL, "tax_id" varchar(40) NOT NULL, "address" text NOT NULL, "emergency_contact" varchar(200) NOT NULL, "photo" varchar(100) NULL, "branch_id" bigint NULL REFERENCES "company_branch" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "department_id" bigint NULL REFERENCES "hr_department" ("id") DEFERRABLE INITIALLY DEFERRED, "designation_id" bigint NULL REFERENCES "hr_designation" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model DisciplinaryRecord
--
CREATE TABLE "hr_disciplinaryrecord" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "date" date NOT NULL, "incident" text NOT NULL, "action_taken" text NOT NULL, "issued_by" varchar(150) NOT NULL, "severity" varchar(10) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Benefit
--
CREATE TABLE "hr_benefit" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "amount" decimal NOT NULL, "frequency" varchar(20) NOT NULL, "description" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model EmployeeContract
--
CREATE TABLE "hr_employeecontract" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "contract_type" varchar(60) NOT NULL, "start_date" date NOT NULL, "end_date" date NULL, "salary" decimal NOT NULL, "terms" text NOT NULL, "status" varchar(20) NOT NULL, "file" varchar(100) NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model EmployeeDocument
--
CREATE TABLE "hr_employeedocument" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "title" varchar(150) NOT NULL, "document_type" varchar(60) NOT NULL, "file" varchar(100) NOT NULL, "expiry_date" date NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model EmployeeLoan
--
CREATE TABLE "hr_employeeloan" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "amount" decimal NOT NULL, "interest_rate" decimal NOT NULL, "monthly_installment" decimal NOT NULL, "start_date" date NOT NULL, "end_date" date NULL, "balance" decimal NOT NULL, "status" varchar(20) NOT NULL, "reason" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Holiday
--
CREATE TABLE "hr_holiday" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "date" date NOT NULL, "description" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model JobOpening
--
CREATE TABLE "hr_jobopening" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "title" varchar(150) NOT NULL, "description" text NOT NULL, "location" varchar(120) NOT NULL, "openings" integer unsigned NOT NULL CHECK ("openings" >= 0), "status" varchar(20) NOT NULL, "posted_on" date NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "department_id" bigint NULL REFERENCES "hr_department" ("id") DEFERRABLE INITIALLY DEFERRED, "designation_id" bigint NULL REFERENCES "hr_designation" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Applicant
--
CREATE TABLE "hr_applicant" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "first_name" varchar(80) NOT NULL, "last_name" varchar(80) NOT NULL, "email" varchar(254) NOT NULL, "phone" varchar(30) NOT NULL, "resume" varchar(100) NULL, "stage" varchar(20) NOT NULL, "notes" text NOT NULL, "applied_at" date NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "job_opening_id" bigint NOT NULL REFERENCES "hr_jobopening" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model LeaveType
--
CREATE TABLE "hr_leavetype" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(80) NOT NULL, "days_per_year" integer unsigned NOT NULL CHECK ("days_per_year" >= 0), "is_paid" bool NOT NULL, "requires_approval" bool NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model LeaveRequest
--
CREATE TABLE "hr_leaverequest" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "start_date" date NOT NULL, "end_date" date NOT NULL, "reason" text NOT NULL, "status" varchar(20) NOT NULL, "approved_at" datetime NULL, "approved_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "leave_type_id" bigint NOT NULL REFERENCES "hr_leavetype" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model PerformanceReview
--
CREATE TABLE "hr_performancereview" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "reviewer_name" varchar(150) NOT NULL, "review_date" date NOT NULL, "period" varchar(60) NOT NULL, "rating" decimal NOT NULL, "strengths" text NOT NULL, "improvements" text NOT NULL, "goals" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Promotion
--
CREATE TABLE "hr_promotion" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "previous_designation" varchar(120) NOT NULL, "effective_date" date NOT NULL, "new_salary" decimal NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "new_designation_id" bigint NULL REFERENCES "hr_designation" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Shift
--
CREATE TABLE "hr_shift" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(80) NOT NULL, "start_time" time NOT NULL, "end_time" time NOT NULL, "description" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Attendance
--
CREATE TABLE "hr_attendance" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "date" date NOT NULL, "status" varchar(20) NOT NULL, "check_in" time NULL, "check_out" time NULL, "remarks" varchar(200) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "shift_id" bigint NULL REFERENCES "hr_shift" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model TrainingRecord
--
CREATE TABLE "hr_trainingrecord" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "title" varchar(150) NOT NULL, "provider" varchar(150) NOT NULL, "start_date" date NOT NULL, "end_date" date NULL, "status" varchar(20) NOT NULL, "cost" decimal NOT NULL, "certificate" varchar(100) NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Transfer
--
CREATE TABLE "hr_transfer" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "effective_date" date NOT NULL, "reason" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "from_branch_id" bigint NULL REFERENCES "company_branch" ("id") DEFERRABLE INITIALLY DEFERRED, "to_branch_id" bigint NULL REFERENCES "company_branch" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create constraint uniq_employee_number_per_company on model employee
--
CREATE TABLE "new__hr_employee" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "employee_number" varchar(30) NOT NULL, "first_name" varchar(80) NOT NULL, "last_name" varchar(80) NOT NULL, "email" varchar(254) NOT NULL, "phone" varchar(30) NOT NULL, "gender" varchar(10) NOT NULL, "date_of_birth" date NULL, "hire_date" date NOT NULL, "manager_name" varchar(150) NOT NULL, "employment_type" varchar(20) NOT NULL, "status" varchar(20) NOT NULL, "basic_salary" decimal NOT NULL, "bank_name" varchar(120) NOT NULL, "bank_account" varchar(60) NOT NULL, "tax_id" varchar(40) NOT NULL, "address" text NOT NULL, "emergency_contact" varchar(200) NOT NULL, "photo" varchar(100) NULL, "branch_id" bigint NULL REFERENCES "company_branch" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "department_id" bigint NULL REFERENCES "hr_department" ("id") DEFERRABLE INITIALLY DEFERRED, "designation_id" bigint NULL REFERENCES "hr_designation" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_employee_number_per_company" UNIQUE ("company_id", "employee_number"));
INSERT INTO "new__hr_employee" ("id", "created_at", "updated_at", "employee_number", "first_name", "last_name", "email", "phone", "gender", "date_of_birth", "hire_date", "manager_name", "employment_type", "status", "basic_salary", "bank_name", "bank_account", "tax_id", "address", "emergency_contact", "photo", "branch_id", "company_id", "created_by_id", "department_id", "designation_id", "user_id") SELECT "id", "created_at", "updated_at", "employee_number", "first_name", "last_name", "email", "phone", "gender", "date_of_birth", "hire_date", "manager_name", "employment_type", "status", "basic_salary", "bank_name", "bank_account", "tax_id", "address", "emergency_contact", "photo", "branch_id", "company_id", "created_by_id", "department_id", "designation_id", "user_id" FROM "hr_employee";
DROP TABLE "hr_employee";
ALTER TABLE "new__hr_employee" RENAME TO "hr_employee";
CREATE INDEX "hr_department_created_at_69cbb566" ON "hr_department" ("created_at");
CREATE INDEX "hr_department_company_id_4857ee51" ON "hr_department" ("company_id");
CREATE INDEX "hr_department_created_by_id_ef72b092" ON "hr_department" ("created_by_id");
CREATE INDEX "hr_designation_created_at_c7ba6eb4" ON "hr_designation" ("created_at");
CREATE INDEX "hr_designation_company_id_3d329e52" ON "hr_designation" ("company_id");
CREATE INDEX "hr_designation_created_by_id_8e7fc3c9" ON "hr_designation" ("created_by_id");
CREATE INDEX "hr_designation_department_id_f3e4adf0" ON "hr_designation" ("department_id");
CREATE INDEX "hr_disciplinaryrecord_created_at_38362d96" ON "hr_disciplinaryrecord" ("created_at");
CREATE INDEX "hr_disciplinaryrecord_company_id_aa53e519" ON "hr_disciplinaryrecord" ("company_id");
CREATE INDEX "hr_disciplinaryrecord_created_by_id_02bcf104" ON "hr_disciplinaryrecord" ("created_by_id");
CREATE INDEX "hr_disciplinaryrecord_employee_id_60ad67c8" ON "hr_disciplinaryrecord" ("employee_id");
CREATE INDEX "hr_benefit_created_at_3cdfab11" ON "hr_benefit" ("created_at");
CREATE INDEX "hr_benefit_company_id_840fa4cf" ON "hr_benefit" ("company_id");
CREATE INDEX "hr_benefit_created_by_id_45af4427" ON "hr_benefit" ("created_by_id");
CREATE INDEX "hr_benefit_employee_id_7a99b490" ON "hr_benefit" ("employee_id");
CREATE INDEX "hr_employeecontract_created_at_f75c17de" ON "hr_employeecontract" ("created_at");
CREATE INDEX "hr_employeecontract_company_id_6cffd71a" ON "hr_employeecontract" ("company_id");
CREATE INDEX "hr_employeecontract_created_by_id_db2a0c02" ON "hr_employeecontract" ("created_by_id");
CREATE INDEX "hr_employeecontract_employee_id_2e345dea" ON "hr_employeecontract" ("employee_id");
CREATE INDEX "hr_employeedocument_created_at_956254fe" ON "hr_employeedocument" ("created_at");
CREATE INDEX "hr_employeedocument_company_id_adc25ec0" ON "hr_employeedocument" ("company_id");
CREATE INDEX "hr_employeedocument_created_by_id_3a1d2d18" ON "hr_employeedocument" ("created_by_id");
CREATE INDEX "hr_employeedocument_employee_id_43d472a1" ON "hr_employeedocument" ("employee_id");
CREATE INDEX "hr_employeeloan_created_at_6c530b63" ON "hr_employeeloan" ("created_at");
CREATE INDEX "hr_employeeloan_company_id_2557ff07" ON "hr_employeeloan" ("company_id");
CREATE INDEX "hr_employeeloan_created_by_id_0ce4145b" ON "hr_employeeloan" ("created_by_id");
CREATE INDEX "hr_employeeloan_employee_id_ad7c2070" ON "hr_employeeloan" ("employee_id");
CREATE INDEX "hr_holiday_created_at_641106f5" ON "hr_holiday" ("created_at");
CREATE INDEX "hr_holiday_company_id_4e325814" ON "hr_holiday" ("company_id");
CREATE INDEX "hr_holiday_created_by_id_d2abeba4" ON "hr_holiday" ("created_by_id");
CREATE INDEX "hr_jobopening_created_at_01234591" ON "hr_jobopening" ("created_at");
CREATE INDEX "hr_jobopening_company_id_0ad97d3f" ON "hr_jobopening" ("company_id");
CREATE INDEX "hr_jobopening_created_by_id_5e71ecd5" ON "hr_jobopening" ("created_by_id");
CREATE INDEX "hr_jobopening_department_id_b9b971e9" ON "hr_jobopening" ("department_id");
CREATE INDEX "hr_jobopening_designation_id_d8513e12" ON "hr_jobopening" ("designation_id");
CREATE INDEX "hr_applicant_created_at_f8973001" ON "hr_applicant" ("created_at");
CREATE INDEX "hr_applicant_company_id_be948d45" ON "hr_applicant" ("company_id");
CREATE INDEX "hr_applicant_created_by_id_67289a1d" ON "hr_applicant" ("created_by_id");
CREATE INDEX "hr_applicant_job_opening_id_8a991183" ON "hr_applicant" ("job_opening_id");
CREATE INDEX "hr_leavetype_created_at_ff68194d" ON "hr_leavetype" ("created_at");
CREATE INDEX "hr_leavetype_company_id_9c36e026" ON "hr_leavetype" ("company_id");
CREATE INDEX "hr_leavetype_created_by_id_edfd42de" ON "hr_leavetype" ("created_by_id");
CREATE INDEX "hr_leaverequest_created_at_ac5583ec" ON "hr_leaverequest" ("created_at");
CREATE INDEX "hr_leaverequest_status_30543dd3" ON "hr_leaverequest" ("status");
CREATE INDEX "hr_leaverequest_approved_by_id_1584e857" ON "hr_leaverequest" ("approved_by_id");
CREATE INDEX "hr_leaverequest_company_id_590105f1" ON "hr_leaverequest" ("company_id");
CREATE INDEX "hr_leaverequest_created_by_id_7d468cfc" ON "hr_leaverequest" ("created_by_id");
CREATE INDEX "hr_leaverequest_employee_id_7b0019ae" ON "hr_leaverequest" ("employee_id");
CREATE INDEX "hr_leaverequest_leave_type_id_a69fe07b" ON "hr_leaverequest" ("leave_type_id");
CREATE INDEX "hr_performancereview_created_at_2679d78b" ON "hr_performancereview" ("created_at");
CREATE INDEX "hr_performancereview_company_id_be503f9a" ON "hr_performancereview" ("company_id");
CREATE INDEX "hr_performancereview_created_by_id_c9ae0575" ON "hr_performancereview" ("created_by_id");
CREATE INDEX "hr_performancereview_employee_id_7270a5cf" ON "hr_performancereview" ("employee_id");
CREATE INDEX "hr_promotion_created_at_725fb09d" ON "hr_promotion" ("created_at");
CREATE INDEX "hr_promotion_company_id_93556d7e" ON "hr_promotion" ("company_id");
CREATE INDEX "hr_promotion_created_by_id_5e1b9142" ON "hr_promotion" ("created_by_id");
CREATE INDEX "hr_promotion_employee_id_ba1c86e1" ON "hr_promotion" ("employee_id");
CREATE INDEX "hr_promotion_new_designation_id_1dfe5022" ON "hr_promotion" ("new_designation_id");
CREATE INDEX "hr_shift_created_at_40dc32b9" ON "hr_shift" ("created_at");
CREATE INDEX "hr_shift_company_id_47249f48" ON "hr_shift" ("company_id");
CREATE INDEX "hr_shift_created_by_id_7100eb8d" ON "hr_shift" ("created_by_id");
CREATE INDEX "hr_attendance_created_at_e262a786" ON "hr_attendance" ("created_at");
CREATE INDEX "hr_attendance_company_id_bdca4284" ON "hr_attendance" ("company_id");
CREATE INDEX "hr_attendance_created_by_id_1a7a9b93" ON "hr_attendance" ("created_by_id");
CREATE INDEX "hr_attendance_employee_id_7ed1b344" ON "hr_attendance" ("employee_id");
CREATE INDEX "hr_attendance_shift_id_f2991864" ON "hr_attendance" ("shift_id");
CREATE INDEX "hr_trainingrecord_created_at_e6cfe404" ON "hr_trainingrecord" ("created_at");
CREATE INDEX "hr_trainingrecord_company_id_6bfe12cd" ON "hr_trainingrecord" ("company_id");
CREATE INDEX "hr_trainingrecord_created_by_id_bca2c03e" ON "hr_trainingrecord" ("created_by_id");
CREATE INDEX "hr_trainingrecord_employee_id_0411624d" ON "hr_trainingrecord" ("employee_id");
CREATE INDEX "hr_transfer_created_at_ef910fd2" ON "hr_transfer" ("created_at");
CREATE INDEX "hr_transfer_company_id_e009e224" ON "hr_transfer" ("company_id");
CREATE INDEX "hr_transfer_created_by_id_d29fe789" ON "hr_transfer" ("created_by_id");
CREATE INDEX "hr_transfer_employee_id_688431c6" ON "hr_transfer" ("employee_id");
CREATE INDEX "hr_transfer_from_branch_id_8827b1ee" ON "hr_transfer" ("from_branch_id");
CREATE INDEX "hr_transfer_to_branch_id_2e27a80c" ON "hr_transfer" ("to_branch_id");
CREATE INDEX "hr_employee_created_at_87f72858" ON "hr_employee" ("created_at");
CREATE INDEX "hr_employee_employee_number_cc98ae29" ON "hr_employee" ("employee_number");
CREATE INDEX "hr_employee_branch_id_07bbf862" ON "hr_employee" ("branch_id");
CREATE INDEX "hr_employee_company_id_39577730" ON "hr_employee" ("company_id");
CREATE INDEX "hr_employee_created_by_id_563f7f03" ON "hr_employee" ("created_by_id");
CREATE INDEX "hr_employee_department_id_0bf585c1" ON "hr_employee" ("department_id");
CREATE INDEX "hr_employee_designation_id_d95c68d0" ON "hr_employee" ("designation_id");
CREATE INDEX "hr_employee_user_id_0b2d424f" ON "hr_employee" ("user_id");
--
-- Create constraint uniq_attendance_per_employee_day on model attendance
--
CREATE TABLE "new__hr_attendance" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "date" date NOT NULL, "status" varchar(20) NOT NULL, "check_in" time NULL, "check_out" time NULL, "remarks" varchar(200) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "shift_id" bigint NULL REFERENCES "hr_shift" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_attendance_per_employee_day" UNIQUE ("company_id", "employee_id", "date"));
INSERT INTO "new__hr_attendance" ("id", "created_at", "updated_at", "date", "status", "check_in", "check_out", "remarks", "company_id", "created_by_id", "employee_id", "shift_id") SELECT "id", "created_at", "updated_at", "date", "status", "check_in", "check_out", "remarks", "company_id", "created_by_id", "employee_id", "shift_id" FROM "hr_attendance";
DROP TABLE "hr_attendance";
ALTER TABLE "new__hr_attendance" RENAME TO "hr_attendance";
CREATE INDEX "hr_attendance_created_at_e262a786" ON "hr_attendance" ("created_at");
CREATE INDEX "hr_attendance_company_id_bdca4284" ON "hr_attendance" ("company_id");
CREATE INDEX "hr_attendance_created_by_id_1a7a9b93" ON "hr_attendance" ("created_by_id");
CREATE INDEX "hr_attendance_employee_id_7ed1b344" ON "hr_attendance" ("employee_id");
CREATE INDEX "hr_attendance_shift_id_f2991864" ON "hr_attendance" ("shift_id");
COMMIT;
-- Migration: payroll.0001_initial
BEGIN;
--
-- Create model Bonus
--
CREATE TABLE "payroll_bonus" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "amount" decimal NOT NULL, "reason" varchar(200) NOT NULL, "date" date NOT NULL, "is_paid" bool NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model OvertimeRecord
--
CREATE TABLE "payroll_overtimerecord" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "date" date NOT NULL, "hours" decimal NOT NULL, "rate_multiplier" decimal NOT NULL, "hourly_rate" decimal NOT NULL, "amount" decimal NOT NULL, "approved" bool NOT NULL, "notes" varchar(200) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Payslip
--
CREATE TABLE "payroll_payslip" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "period_start" date NOT NULL, "period_end" date NOT NULL, "pay_date" date NULL, "basic_salary" decimal NOT NULL, "allowances" decimal NOT NULL, "overtime" decimal NOT NULL, "bonus" decimal NOT NULL, "gross_salary" decimal NOT NULL, "tax" decimal NOT NULL, "pension" decimal NOT NULL, "loan_deduction" decimal NOT NULL, "other_deductions" decimal NOT NULL, "total_deductions" decimal NOT NULL, "net_salary" decimal NOT NULL, "status" varchar(20) NOT NULL, "notes" text NOT NULL, "paid_at" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model PayslipLine
--
CREATE TABLE "payroll_payslipline" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(100) NOT NULL, "category" varchar(20) NOT NULL, "amount" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "payslip_id" bigint NOT NULL REFERENCES "payroll_payslip" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model SalaryStructure
--
CREATE TABLE "payroll_salarystructure" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "basic_salary" decimal NOT NULL, "house_allowance" decimal NOT NULL, "transport_allowance" decimal NOT NULL, "medical_allowance" decimal NOT NULL, "other_allowances" decimal NOT NULL, "tax_rate" decimal NOT NULL, "pension_rate" decimal NOT NULL, "other_deductions" decimal NOT NULL, "is_active" bool NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Add field structure to payslip
--
ALTER TABLE "payroll_payslip" ADD COLUMN "structure_id" bigint NULL REFERENCES "payroll_salarystructure" ("id") DEFERRABLE INITIALLY DEFERRED;
--
-- Create model TaxBracket
--
CREATE TABLE "payroll_taxbracket" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(80) NOT NULL, "min_income" decimal NOT NULL, "max_income" decimal NULL, "rate" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create constraint uniq_payslip_number_per_company on model payslip
--
CREATE TABLE "new__payroll_payslip" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "period_start" date NOT NULL, "period_end" date NOT NULL, "pay_date" date NULL, "basic_salary" decimal NOT NULL, "allowances" decimal NOT NULL, "overtime" decimal NOT NULL, "bonus" decimal NOT NULL, "gross_salary" decimal NOT NULL, "tax" decimal NOT NULL, "pension" decimal NOT NULL, "loan_deduction" decimal NOT NULL, "other_deductions" decimal NOT NULL, "total_deductions" decimal NOT NULL, "net_salary" decimal NOT NULL, "status" varchar(20) NOT NULL, "notes" text NOT NULL, "paid_at" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "structure_id" bigint NULL REFERENCES "payroll_salarystructure" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_payslip_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__payroll_payslip" ("id", "created_at", "updated_at", "number", "period_start", "period_end", "pay_date", "basic_salary", "allowances", "overtime", "bonus", "gross_salary", "tax", "pension", "loan_deduction", "other_deductions", "total_deductions", "net_salary", "status", "notes", "paid_at", "company_id", "created_by_id", "employee_id", "journal_entry_id", "structure_id") SELECT "id", "created_at", "updated_at", "number", "period_start", "period_end", "pay_date", "basic_salary", "allowances", "overtime", "bonus", "gross_salary", "tax", "pension", "loan_deduction", "other_deductions", "total_deductions", "net_salary", "status", "notes", "paid_at", "company_id", "created_by_id", "employee_id", "journal_entry_id", "structure_id" FROM "payroll_payslip";
DROP TABLE "payroll_payslip";
ALTER TABLE "new__payroll_payslip" RENAME TO "payroll_payslip";
CREATE INDEX "payroll_bonus_created_at_25c7e796" ON "payroll_bonus" ("created_at");
CREATE INDEX "payroll_bonus_company_id_db4236e4" ON "payroll_bonus" ("company_id");
CREATE INDEX "payroll_bonus_created_by_id_81406945" ON "payroll_bonus" ("created_by_id");
CREATE INDEX "payroll_bonus_employee_id_536dfd8a" ON "payroll_bonus" ("employee_id");
CREATE INDEX "payroll_overtimerecord_created_at_679fccc5" ON "payroll_overtimerecord" ("created_at");
CREATE INDEX "payroll_overtimerecord_company_id_c8ecf33b" ON "payroll_overtimerecord" ("company_id");
CREATE INDEX "payroll_overtimerecord_created_by_id_41fee6f7" ON "payroll_overtimerecord" ("created_by_id");
CREATE INDEX "payroll_overtimerecord_employee_id_b1d68019" ON "payroll_overtimerecord" ("employee_id");
CREATE INDEX "payroll_payslipline_created_at_2cc2e48f" ON "payroll_payslipline" ("created_at");
CREATE INDEX "payroll_payslipline_company_id_ee0485eb" ON "payroll_payslipline" ("company_id");
CREATE INDEX "payroll_payslipline_created_by_id_0e77222d" ON "payroll_payslipline" ("created_by_id");
CREATE INDEX "payroll_payslipline_payslip_id_dff0bc38" ON "payroll_payslipline" ("payslip_id");
CREATE INDEX "payroll_salarystructure_created_at_4cf87cd6" ON "payroll_salarystructure" ("created_at");
CREATE INDEX "payroll_salarystructure_company_id_747c4869" ON "payroll_salarystructure" ("company_id");
CREATE INDEX "payroll_salarystructure_created_by_id_d5258e7b" ON "payroll_salarystructure" ("created_by_id");
CREATE INDEX "payroll_salarystructure_employee_id_98996e15" ON "payroll_salarystructure" ("employee_id");
CREATE INDEX "payroll_taxbracket_created_at_3397ef8a" ON "payroll_taxbracket" ("created_at");
CREATE INDEX "payroll_taxbracket_company_id_1081ede2" ON "payroll_taxbracket" ("company_id");
CREATE INDEX "payroll_taxbracket_created_by_id_9debe17b" ON "payroll_taxbracket" ("created_by_id");
CREATE INDEX "payroll_payslip_created_at_1b6df3c6" ON "payroll_payslip" ("created_at");
CREATE INDEX "payroll_payslip_number_1f9cebfe" ON "payroll_payslip" ("number");
CREATE INDEX "payroll_payslip_status_1cb3507b" ON "payroll_payslip" ("status");
CREATE INDEX "payroll_payslip_company_id_cd1d3d16" ON "payroll_payslip" ("company_id");
CREATE INDEX "payroll_payslip_created_by_id_c32cd835" ON "payroll_payslip" ("created_by_id");
CREATE INDEX "payroll_payslip_employee_id_ebd9ca04" ON "payroll_payslip" ("employee_id");
CREATE INDEX "payroll_payslip_journal_entry_id_08544efd" ON "payroll_payslip" ("journal_entry_id");
CREATE INDEX "payroll_payslip_structure_id_bfda01ef" ON "payroll_payslip" ("structure_id");
COMMIT;
-- Migration: customers.0001_initial
BEGIN;
--
-- Create model Customer
--
CREATE TABLE "customers_customer" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(180) NOT NULL, "customer_type" varchar(20) NOT NULL, "email" varchar(254) NOT NULL, "phone" varchar(30) NOT NULL, "contact_person" varchar(150) NOT NULL, "address" text NOT NULL, "city" varchar(100) NOT NULL, "country" varchar(100) NOT NULL, "tax_id" varchar(50) NOT NULL, "credit_limit" decimal NOT NULL, "payment_terms_days" integer unsigned NOT NULL CHECK ("payment_terms_days" >= 0), "is_active" bool NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "customers_customer_created_at_b0f7c38c" ON "customers_customer" ("created_at");
CREATE INDEX "customers_customer_company_id_d9d820a0" ON "customers_customer" ("company_id");
CREATE INDEX "customers_customer_created_by_id_e3e9e010" ON "customers_customer" ("created_by_id");
COMMIT;
-- Migration: crm.0001_initial
BEGIN;
--
-- Create model Campaign
--
CREATE TABLE "crm_campaign" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(150) NOT NULL, "channel" varchar(80) NOT NULL, "budget" decimal NOT NULL, "start_date" date NULL, "end_date" date NULL, "status" varchar(20) NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Lead
--
CREATE TABLE "crm_lead" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(150) NOT NULL, "company_name" varchar(180) NOT NULL, "email" varchar(254) NOT NULL, "phone" varchar(30) NOT NULL, "source" varchar(80) NOT NULL, "status" varchar(20) NOT NULL, "estimated_value" decimal NOT NULL, "notes" text NOT NULL, "assigned_to_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "campaign_id" bigint NULL REFERENCES "crm_campaign" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Contact
--
CREATE TABLE "crm_contact" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "first_name" varchar(80) NOT NULL, "last_name" varchar(80) NOT NULL, "email" varchar(254) NOT NULL, "phone" varchar(30) NOT NULL, "position" varchar(100) NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "lead_id" bigint NULL REFERENCES "crm_lead" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Opportunity
--
CREATE TABLE "crm_opportunity" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(180) NOT NULL, "stage" varchar(20) NOT NULL, "amount" decimal NOT NULL, "probability" smallint unsigned NOT NULL CHECK ("probability" >= 0), "expected_close_date" date NULL, "notes" text NOT NULL, "campaign_id" bigint NULL REFERENCES "crm_campaign" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "lead_id" bigint NULL REFERENCES "crm_lead" ("id") DEFERRABLE INITIALLY DEFERRED, "owner_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model FollowUp
--
CREATE TABLE "crm_followup" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "due_date" date NOT NULL, "channel" varchar(20) NOT NULL, "subject" varchar(180) NOT NULL, "notes" text NOT NULL, "completed" bool NOT NULL, "assigned_to_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "lead_id" bigint NULL REFERENCES "crm_lead" ("id") DEFERRABLE INITIALLY DEFERRED, "opportunity_id" bigint NULL REFERENCES "crm_opportunity" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model EmailTracking
--
CREATE TABLE "crm_emailtracking" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "token" char(32) NOT NULL UNIQUE, "recipient_email" varchar(254) NOT NULL, "subject" varchar(200) NOT NULL, "sent_at" datetime NOT NULL, "opened_at" datetime NULL, "opens_count" integer unsigned NOT NULL CHECK ("opens_count" >= 0), "body" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "lead_id" bigint NULL REFERENCES "crm_lead" ("id") DEFERRABLE INITIALLY DEFERRED, "opportunity_id" bigint NULL REFERENCES "crm_opportunity" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model CrmTask
--
CREATE TABLE "crm_crmtask" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "title" varchar(180) NOT NULL, "due_date" date NULL, "priority" varchar(10) NOT NULL, "status" varchar(20) NOT NULL, "notes" text NOT NULL, "assigned_to_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "lead_id" bigint NULL REFERENCES "crm_lead" ("id") DEFERRABLE INITIALLY DEFERRED, "opportunity_id" bigint NULL REFERENCES "crm_opportunity" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model CrmNote
--
CREATE TABLE "crm_crmnote" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "note" text NOT NULL, "author_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "lead_id" bigint NULL REFERENCES "crm_lead" ("id") DEFERRABLE INITIALLY DEFERRED, "opportunity_id" bigint NULL REFERENCES "crm_opportunity" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "crm_campaign_created_at_d2dcd0a1" ON "crm_campaign" ("created_at");
CREATE INDEX "crm_campaign_company_id_2e3454f5" ON "crm_campaign" ("company_id");
CREATE INDEX "crm_campaign_created_by_id_1b2a4e4f" ON "crm_campaign" ("created_by_id");
CREATE INDEX "crm_lead_created_at_bab55e89" ON "crm_lead" ("created_at");
CREATE INDEX "crm_lead_status_526ebf3b" ON "crm_lead" ("status");
CREATE INDEX "crm_lead_assigned_to_id_d2e8614f" ON "crm_lead" ("assigned_to_id");
CREATE INDEX "crm_lead_campaign_id_d5bab148" ON "crm_lead" ("campaign_id");
CREATE INDEX "crm_lead_company_id_a70d7b4c" ON "crm_lead" ("company_id");
CREATE INDEX "crm_lead_created_by_id_b9794242" ON "crm_lead" ("created_by_id");
CREATE INDEX "crm_lead_customer_id_953c1e6e" ON "crm_lead" ("customer_id");
CREATE INDEX "crm_contact_created_at_67bd9b6e" ON "crm_contact" ("created_at");
CREATE INDEX "crm_contact_company_id_5104bcf2" ON "crm_contact" ("company_id");
CREATE INDEX "crm_contact_created_by_id_e44daf78" ON "crm_contact" ("created_by_id");
CREATE INDEX "crm_contact_customer_id_1dc5264b" ON "crm_contact" ("customer_id");
CREATE INDEX "crm_contact_lead_id_8c7475e8" ON "crm_contact" ("lead_id");
CREATE INDEX "crm_opportunity_created_at_1034115c" ON "crm_opportunity" ("created_at");
CREATE INDEX "crm_opportunity_stage_d5fa946d" ON "crm_opportunity" ("stage");
CREATE INDEX "crm_opportunity_campaign_id_cc4441b3" ON "crm_opportunity" ("campaign_id");
CREATE INDEX "crm_opportunity_company_id_43b359df" ON "crm_opportunity" ("company_id");
CREATE INDEX "crm_opportunity_created_by_id_7bebf7f6" ON "crm_opportunity" ("created_by_id");
CREATE INDEX "crm_opportunity_customer_id_8d387d8e" ON "crm_opportunity" ("customer_id");
CREATE INDEX "crm_opportunity_lead_id_e7f2f628" ON "crm_opportunity" ("lead_id");
CREATE INDEX "crm_opportunity_owner_id_9647aa78" ON "crm_opportunity" ("owner_id");
CREATE INDEX "crm_followup_created_at_5aba7cfb" ON "crm_followup" ("created_at");
CREATE INDEX "crm_followup_assigned_to_id_7ac008a5" ON "crm_followup" ("assigned_to_id");
CREATE INDEX "crm_followup_company_id_3898ecb7" ON "crm_followup" ("company_id");
CREATE INDEX "crm_followup_created_by_id_d625b82c" ON "crm_followup" ("created_by_id");
CREATE INDEX "crm_followup_customer_id_b684eda4" ON "crm_followup" ("customer_id");
CREATE INDEX "crm_followup_lead_id_c3df1e23" ON "crm_followup" ("lead_id");
CREATE INDEX "crm_followup_opportunity_id_f5370c3b" ON "crm_followup" ("opportunity_id");
CREATE INDEX "crm_emailtracking_created_at_4834ac7f" ON "crm_emailtracking" ("created_at");
CREATE INDEX "crm_emailtracking_company_id_89cf2761" ON "crm_emailtracking" ("company_id");
CREATE INDEX "crm_emailtracking_created_by_id_dc2054b6" ON "crm_emailtracking" ("created_by_id");
CREATE INDEX "crm_emailtracking_lead_id_04696ec5" ON "crm_emailtracking" ("lead_id");
CREATE INDEX "crm_emailtracking_opportunity_id_9d98f469" ON "crm_emailtracking" ("opportunity_id");
CREATE INDEX "crm_crmtask_created_at_b9053b4f" ON "crm_crmtask" ("created_at");
CREATE INDEX "crm_crmtask_assigned_to_id_7e685e95" ON "crm_crmtask" ("assigned_to_id");
CREATE INDEX "crm_crmtask_company_id_728e5bc6" ON "crm_crmtask" ("company_id");
CREATE INDEX "crm_crmtask_created_by_id_70bd1aae" ON "crm_crmtask" ("created_by_id");
CREATE INDEX "crm_crmtask_lead_id_151c0e66" ON "crm_crmtask" ("lead_id");
CREATE INDEX "crm_crmtask_opportunity_id_d0a54018" ON "crm_crmtask" ("opportunity_id");
CREATE INDEX "crm_crmnote_created_at_d70e9c24" ON "crm_crmnote" ("created_at");
CREATE INDEX "crm_crmnote_author_id_ffc66bce" ON "crm_crmnote" ("author_id");
CREATE INDEX "crm_crmnote_company_id_1ecf3581" ON "crm_crmnote" ("company_id");
CREATE INDEX "crm_crmnote_created_by_id_e6e19b3a" ON "crm_crmnote" ("created_by_id");
CREATE INDEX "crm_crmnote_customer_id_09451fa6" ON "crm_crmnote" ("customer_id");
CREATE INDEX "crm_crmnote_lead_id_2146fe5c" ON "crm_crmnote" ("lead_id");
CREATE INDEX "crm_crmnote_opportunity_id_e65e6758" ON "crm_crmnote" ("opportunity_id");
COMMIT;
-- Migration: suppliers.0001_initial
BEGIN;
--
-- Create model Supplier
--
CREATE TABLE "suppliers_supplier" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(180) NOT NULL, "contact_person" varchar(150) NOT NULL, "email" varchar(254) NOT NULL, "phone" varchar(30) NOT NULL, "address" text NOT NULL, "city" varchar(100) NOT NULL, "country" varchar(100) NOT NULL, "tax_id" varchar(50) NOT NULL, "bank_name" varchar(120) NOT NULL, "bank_account" varchar(60) NOT NULL, "payment_terms_days" integer unsigned NOT NULL CHECK ("payment_terms_days" >= 0), "rating" decimal NOT NULL, "is_active" bool NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "suppliers_supplier_created_at_cdb4b477" ON "suppliers_supplier" ("created_at");
CREATE INDEX "suppliers_supplier_company_id_865b46e8" ON "suppliers_supplier" ("company_id");
CREATE INDEX "suppliers_supplier_created_by_id_6d4c0d43" ON "suppliers_supplier" ("created_by_id");
COMMIT;
-- Migration: warehouse.0001_initial
BEGIN;
--
-- Create model Warehouse
--
CREATE TABLE "warehouse_warehouse" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(150) NOT NULL, "code" varchar(30) NOT NULL, "address" text NOT NULL, "city" varchar(100) NOT NULL, "manager_name" varchar(150) NOT NULL, "phone" varchar(30) NOT NULL, "is_default" bool NOT NULL, "is_active" bool NOT NULL, "branch_id" bigint NULL REFERENCES "company_branch" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_warehouse_code_per_company" UNIQUE ("company_id", "code"));
CREATE INDEX "warehouse_warehouse_created_at_f78f07a8" ON "warehouse_warehouse" ("created_at");
CREATE INDEX "warehouse_warehouse_branch_id_f811f36b" ON "warehouse_warehouse" ("branch_id");
CREATE INDEX "warehouse_warehouse_company_id_3a1e4b9b" ON "warehouse_warehouse" ("company_id");
CREATE INDEX "warehouse_warehouse_created_by_id_0c898865" ON "warehouse_warehouse" ("created_by_id");
COMMIT;
-- Migration: inventory.0001_initial
BEGIN;
--
-- Create model ProductCategory
--
CREATE TABLE "inventory_productcategory" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "description" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Product
--
CREATE TABLE "inventory_product" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "sku" varchar(60) NOT NULL, "name" varchar(180) NOT NULL, "description" text NOT NULL, "unit" varchar(20) NOT NULL, "product_type" varchar(10) NOT NULL, "barcode" varchar(80) NOT NULL, "cost_price" decimal NOT NULL, "sale_price" decimal NOT NULL, "tax_rate" decimal NOT NULL, "reorder_level" decimal NOT NULL, "track_batches" bool NOT NULL, "is_active" bool NOT NULL, "image" varchar(100) NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "category_id" bigint NULL REFERENCES "inventory_productcategory" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model StockItem
--
CREATE TABLE "inventory_stockitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "batch_number" varchar(60) NOT NULL, "expiry_date" date NULL, "quantity" decimal NOT NULL, "unit_cost" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NOT NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model StockMove
--
CREATE TABLE "inventory_stockmove" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "move_type" varchar(12) NOT NULL, "quantity" decimal NOT NULL, "unit_cost" decimal NOT NULL, "reference" varchar(80) NOT NULL, "batch_number" varchar(60) NOT NULL, "expiry_date" date NULL, "notes" varchar(250) NOT NULL, "moved_at" datetime NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "destination_warehouse_id" bigint NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NOT NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model StockTransfer
--
CREATE TABLE "inventory_stocktransfer" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "quantity" decimal NOT NULL, "status" varchar(20) NOT NULL, "notes" varchar(250) NOT NULL, "completed_at" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "from_warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NOT NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED, "to_warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create constraint uniq_product_sku_per_company on model product
--
CREATE TABLE "new__inventory_product" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "sku" varchar(60) NOT NULL, "name" varchar(180) NOT NULL, "description" text NOT NULL, "unit" varchar(20) NOT NULL, "product_type" varchar(10) NOT NULL, "barcode" varchar(80) NOT NULL, "cost_price" decimal NOT NULL, "sale_price" decimal NOT NULL, "tax_rate" decimal NOT NULL, "reorder_level" decimal NOT NULL, "track_batches" bool NOT NULL, "is_active" bool NOT NULL, "image" varchar(100) NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "category_id" bigint NULL REFERENCES "inventory_productcategory" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_product_sku_per_company" UNIQUE ("company_id", "sku"));
INSERT INTO "new__inventory_product" ("id", "created_at", "updated_at", "sku", "name", "description", "unit", "product_type", "barcode", "cost_price", "sale_price", "tax_rate", "reorder_level", "track_batches", "is_active", "image", "company_id", "created_by_id", "category_id") SELECT "id", "created_at", "updated_at", "sku", "name", "description", "unit", "product_type", "barcode", "cost_price", "sale_price", "tax_rate", "reorder_level", "track_batches", "is_active", "image", "company_id", "created_by_id", "category_id" FROM "inventory_product";
DROP TABLE "inventory_product";
ALTER TABLE "new__inventory_product" RENAME TO "inventory_product";
CREATE INDEX "inventory_productcategory_created_at_1f929ae5" ON "inventory_productcategory" ("created_at");
CREATE INDEX "inventory_productcategory_company_id_345665a5" ON "inventory_productcategory" ("company_id");
CREATE INDEX "inventory_productcategory_created_by_id_3faba82f" ON "inventory_productcategory" ("created_by_id");
CREATE INDEX "inventory_stockitem_created_at_8504c2bf" ON "inventory_stockitem" ("created_at");
CREATE INDEX "inventory_stockitem_company_id_cf03899e" ON "inventory_stockitem" ("company_id");
CREATE INDEX "inventory_stockitem_created_by_id_30402939" ON "inventory_stockitem" ("created_by_id");
CREATE INDEX "inventory_stockitem_product_id_90083cf4" ON "inventory_stockitem" ("product_id");
CREATE INDEX "inventory_stockitem_warehouse_id_4607d99a" ON "inventory_stockitem" ("warehouse_id");
CREATE INDEX "inventory_stockmove_created_at_bba46b9f" ON "inventory_stockmove" ("created_at");
CREATE INDEX "inventory_stockmove_moved_at_de2c7fe5" ON "inventory_stockmove" ("moved_at");
CREATE INDEX "inventory_stockmove_company_id_e280cfe5" ON "inventory_stockmove" ("company_id");
CREATE INDEX "inventory_stockmove_created_by_id_fda40a56" ON "inventory_stockmove" ("created_by_id");
CREATE INDEX "inventory_stockmove_destination_warehouse_id_ceaba580" ON "inventory_stockmove" ("destination_warehouse_id");
CREATE INDEX "inventory_stockmove_product_id_f5fac990" ON "inventory_stockmove" ("product_id");
CREATE INDEX "inventory_stockmove_warehouse_id_c69766d4" ON "inventory_stockmove" ("warehouse_id");
CREATE INDEX "inventory_stocktransfer_created_at_cc68183e" ON "inventory_stocktransfer" ("created_at");
CREATE INDEX "inventory_stocktransfer_number_28573dc9" ON "inventory_stocktransfer" ("number");
CREATE INDEX "inventory_stocktransfer_company_id_90175160" ON "inventory_stocktransfer" ("company_id");
CREATE INDEX "inventory_stocktransfer_created_by_id_4b71f1b5" ON "inventory_stocktransfer" ("created_by_id");
CREATE INDEX "inventory_stocktransfer_from_warehouse_id_915a0851" ON "inventory_stocktransfer" ("from_warehouse_id");
CREATE INDEX "inventory_stocktransfer_product_id_c8e46fd6" ON "inventory_stocktransfer" ("product_id");
CREATE INDEX "inventory_stocktransfer_to_warehouse_id_68d09326" ON "inventory_stocktransfer" ("to_warehouse_id");
CREATE INDEX "inventory_product_created_at_7f164833" ON "inventory_product" ("created_at");
CREATE INDEX "inventory_product_barcode_69d7d92c" ON "inventory_product" ("barcode");
CREATE INDEX "inventory_product_company_id_2757a1fd" ON "inventory_product" ("company_id");
CREATE INDEX "inventory_product_created_by_id_acb3b5df" ON "inventory_product" ("created_by_id");
CREATE INDEX "inventory_product_category_id_c907876e" ON "inventory_product" ("category_id");
--
-- Create constraint uniq_stock_item_batch on model stockitem
--
CREATE TABLE "new__inventory_stockitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "batch_number" varchar(60) NOT NULL, "expiry_date" date NULL, "quantity" decimal NOT NULL, "unit_cost" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NOT NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_stock_item_batch" UNIQUE ("company_id", "product_id", "warehouse_id", "batch_number"));
INSERT INTO "new__inventory_stockitem" ("id", "created_at", "updated_at", "batch_number", "expiry_date", "quantity", "unit_cost", "company_id", "created_by_id", "product_id", "warehouse_id") SELECT "id", "created_at", "updated_at", "batch_number", "expiry_date", "quantity", "unit_cost", "company_id", "created_by_id", "product_id", "warehouse_id" FROM "inventory_stockitem";
DROP TABLE "inventory_stockitem";
ALTER TABLE "new__inventory_stockitem" RENAME TO "inventory_stockitem";
CREATE INDEX "inventory_stockitem_created_at_8504c2bf" ON "inventory_stockitem" ("created_at");
CREATE INDEX "inventory_stockitem_company_id_cf03899e" ON "inventory_stockitem" ("company_id");
CREATE INDEX "inventory_stockitem_created_by_id_30402939" ON "inventory_stockitem" ("created_by_id");
CREATE INDEX "inventory_stockitem_product_id_90083cf4" ON "inventory_stockitem" ("product_id");
CREATE INDEX "inventory_stockitem_warehouse_id_4607d99a" ON "inventory_stockitem" ("warehouse_id");
--
-- Create constraint uniq_transfer_number_per_company on model stocktransfer
--
CREATE TABLE "new__inventory_stocktransfer" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "quantity" decimal NOT NULL, "status" varchar(20) NOT NULL, "notes" varchar(250) NOT NULL, "completed_at" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "from_warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NOT NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED, "to_warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_transfer_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__inventory_stocktransfer" ("id", "created_at", "updated_at", "number", "quantity", "status", "notes", "completed_at", "company_id", "created_by_id", "from_warehouse_id", "product_id", "to_warehouse_id") SELECT "id", "created_at", "updated_at", "number", "quantity", "status", "notes", "completed_at", "company_id", "created_by_id", "from_warehouse_id", "product_id", "to_warehouse_id" FROM "inventory_stocktransfer";
DROP TABLE "inventory_stocktransfer";
ALTER TABLE "new__inventory_stocktransfer" RENAME TO "inventory_stocktransfer";
CREATE INDEX "inventory_stocktransfer_created_at_cc68183e" ON "inventory_stocktransfer" ("created_at");
CREATE INDEX "inventory_stocktransfer_number_28573dc9" ON "inventory_stocktransfer" ("number");
CREATE INDEX "inventory_stocktransfer_company_id_90175160" ON "inventory_stocktransfer" ("company_id");
CREATE INDEX "inventory_stocktransfer_created_by_id_4b71f1b5" ON "inventory_stocktransfer" ("created_by_id");
CREATE INDEX "inventory_stocktransfer_from_warehouse_id_915a0851" ON "inventory_stocktransfer" ("from_warehouse_id");
CREATE INDEX "inventory_stocktransfer_product_id_c8e46fd6" ON "inventory_stocktransfer" ("product_id");
CREATE INDEX "inventory_stocktransfer_to_warehouse_id_68d09326" ON "inventory_stocktransfer" ("to_warehouse_id");
COMMIT;
-- Migration: procurement.0001_initial
BEGIN;
--
-- Create model GoodsReceivedNote
--
CREATE TABLE "procurement_goodsreceivednote" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "received_date" date NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "received_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model GRNItem
--
CREATE TABLE "procurement_grnitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "description" varchar(200) NOT NULL, "quantity" decimal NOT NULL, "unit_cost" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "grn_id" bigint NOT NULL REFERENCES "procurement_goodsreceivednote" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model PurchaseOrder
--
CREATE TABLE "procurement_purchaseorder" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "order_date" date NOT NULL, "expected_date" date NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "supplier_id" bigint NOT NULL REFERENCES "suppliers_supplier" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Add field purchase_order to goodsreceivednote
--
CREATE TABLE "new__procurement_goodsreceivednote" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "received_date" date NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "received_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, "purchase_order_id" bigint NOT NULL REFERENCES "procurement_purchaseorder" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__procurement_goodsreceivednote" ("id", "created_at", "updated_at", "number", "received_date", "notes", "company_id", "created_by_id", "journal_entry_id", "received_by_id", "warehouse_id", "purchase_order_id") SELECT "id", "created_at", "updated_at", "number", "received_date", "notes", "company_id", "created_by_id", "journal_entry_id", "received_by_id", "warehouse_id", NULL FROM "procurement_goodsreceivednote";
DROP TABLE "procurement_goodsreceivednote";
ALTER TABLE "new__procurement_goodsreceivednote" RENAME TO "procurement_goodsreceivednote";
CREATE INDEX "procurement_grnitem_created_at_f2bbd0db" ON "procurement_grnitem" ("created_at");
CREATE INDEX "procurement_grnitem_company_id_34bf19ac" ON "procurement_grnitem" ("company_id");
CREATE INDEX "procurement_grnitem_created_by_id_74496246" ON "procurement_grnitem" ("created_by_id");
CREATE INDEX "procurement_grnitem_grn_id_fda1ebd6" ON "procurement_grnitem" ("grn_id");
CREATE INDEX "procurement_grnitem_product_id_172cfca5" ON "procurement_grnitem" ("product_id");
CREATE INDEX "procurement_purchaseorder_created_at_3e300711" ON "procurement_purchaseorder" ("created_at");
CREATE INDEX "procurement_purchaseorder_number_edeec7c6" ON "procurement_purchaseorder" ("number");
CREATE INDEX "procurement_purchaseorder_status_62de44fa" ON "procurement_purchaseorder" ("status");
CREATE INDEX "procurement_purchaseorder_company_id_5670134d" ON "procurement_purchaseorder" ("company_id");
CREATE INDEX "procurement_purchaseorder_created_by_id_58e96062" ON "procurement_purchaseorder" ("created_by_id");
CREATE INDEX "procurement_purchaseorder_supplier_id_119eb9cd" ON "procurement_purchaseorder" ("supplier_id");
CREATE INDEX "procurement_purchaseorder_warehouse_id_dad83760" ON "procurement_purchaseorder" ("warehouse_id");
CREATE INDEX "procurement_goodsreceivednote_created_at_d7fb05d4" ON "procurement_goodsreceivednote" ("created_at");
CREATE INDEX "procurement_goodsreceivednote_number_ba06fafc" ON "procurement_goodsreceivednote" ("number");
CREATE INDEX "procurement_goodsreceivednote_company_id_eba4b939" ON "procurement_goodsreceivednote" ("company_id");
CREATE INDEX "procurement_goodsreceivednote_created_by_id_31d208e5" ON "procurement_goodsreceivednote" ("created_by_id");
CREATE INDEX "procurement_goodsreceivednote_journal_entry_id_61ee037a" ON "procurement_goodsreceivednote" ("journal_entry_id");
CREATE INDEX "procurement_goodsreceivednote_received_by_id_7144b54e" ON "procurement_goodsreceivednote" ("received_by_id");
CREATE INDEX "procurement_goodsreceivednote_warehouse_id_d20ebd84" ON "procurement_goodsreceivednote" ("warehouse_id");
CREATE INDEX "procurement_goodsreceivednote_purchase_order_id_be4fb741" ON "procurement_goodsreceivednote" ("purchase_order_id");
--
-- Create model PurchaseOrderItem
--
CREATE TABLE "procurement_purchaseorderitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "description" varchar(200) NOT NULL, "quantity" decimal NOT NULL, "unit_cost" decimal NOT NULL, "tax_rate" decimal NOT NULL, "received_quantity" decimal NOT NULL, "line_total" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED, "purchase_order_id" bigint NOT NULL REFERENCES "procurement_purchaseorder" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model RFQ
--
CREATE TABLE "procurement_rfq" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "title" varchar(180) NOT NULL, "description" text NOT NULL, "issue_date" date NOT NULL, "deadline" date NULL, "status" varchar(20) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "supplier_id" bigint NULL REFERENCES "suppliers_supplier" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model RFQItem
--
CREATE TABLE "procurement_rfqitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "description" varchar(200) NOT NULL, "quantity" decimal NOT NULL, "target_price" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED, "rfq_id" bigint NOT NULL REFERENCES "procurement_rfq" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model SupplierRating
--
CREATE TABLE "procurement_supplierrating" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "quality" smallint unsigned NOT NULL CHECK ("quality" >= 0), "delivery" smallint unsigned NOT NULL CHECK ("delivery" >= 0), "price" smallint unsigned NOT NULL CHECK ("price" >= 0), "comments" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "purchase_order_id" bigint NULL REFERENCES "procurement_purchaseorder" ("id") DEFERRABLE INITIALLY DEFERRED, "rated_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "supplier_id" bigint NOT NULL REFERENCES "suppliers_supplier" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model VendorPayment
--
CREATE TABLE "procurement_vendorpayment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "payment_date" date NOT NULL, "amount" decimal NOT NULL, "method" varchar(20) NOT NULL, "reference" varchar(80) NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "purchase_order_id" bigint NULL REFERENCES "procurement_purchaseorder" ("id") DEFERRABLE INITIALLY DEFERRED, "supplier_id" bigint NOT NULL REFERENCES "suppliers_supplier" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create constraint uniq_purchase_order_number_per_company on model purchaseorder
--
CREATE TABLE "new__procurement_purchaseorder" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "order_date" date NOT NULL, "expected_date" date NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "supplier_id" bigint NOT NULL REFERENCES "suppliers_supplier" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_purchase_order_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__procurement_purchaseorder" ("id", "created_at", "updated_at", "number", "order_date", "expected_date", "status", "subtotal", "tax_amount", "total", "notes", "company_id", "created_by_id", "supplier_id", "warehouse_id") SELECT "id", "created_at", "updated_at", "number", "order_date", "expected_date", "status", "subtotal", "tax_amount", "total", "notes", "company_id", "created_by_id", "supplier_id", "warehouse_id" FROM "procurement_purchaseorder";
DROP TABLE "procurement_purchaseorder";
ALTER TABLE "new__procurement_purchaseorder" RENAME TO "procurement_purchaseorder";
CREATE INDEX "procurement_purchaseorderitem_created_at_e5f3fcc4" ON "procurement_purchaseorderitem" ("created_at");
CREATE INDEX "procurement_purchaseorderitem_company_id_2bc7191c" ON "procurement_purchaseorderitem" ("company_id");
CREATE INDEX "procurement_purchaseorderitem_created_by_id_16e3758e" ON "procurement_purchaseorderitem" ("created_by_id");
CREATE INDEX "procurement_purchaseorderitem_product_id_7a1ab16e" ON "procurement_purchaseorderitem" ("product_id");
CREATE INDEX "procurement_purchaseorderitem_purchase_order_id_4c09da2b" ON "procurement_purchaseorderitem" ("purchase_order_id");
CREATE INDEX "procurement_rfq_created_at_89b80a78" ON "procurement_rfq" ("created_at");
CREATE INDEX "procurement_rfq_number_1330bdad" ON "procurement_rfq" ("number");
CREATE INDEX "procurement_rfq_company_id_bbd9f879" ON "procurement_rfq" ("company_id");
CREATE INDEX "procurement_rfq_created_by_id_49bf2954" ON "procurement_rfq" ("created_by_id");
CREATE INDEX "procurement_rfq_supplier_id_3a09d440" ON "procurement_rfq" ("supplier_id");
CREATE INDEX "procurement_rfqitem_created_at_6227084d" ON "procurement_rfqitem" ("created_at");
CREATE INDEX "procurement_rfqitem_company_id_8a8e1308" ON "procurement_rfqitem" ("company_id");
CREATE INDEX "procurement_rfqitem_created_by_id_d9b7ffdb" ON "procurement_rfqitem" ("created_by_id");
CREATE INDEX "procurement_rfqitem_product_id_8da212f2" ON "procurement_rfqitem" ("product_id");
CREATE INDEX "procurement_rfqitem_rfq_id_1e717be4" ON "procurement_rfqitem" ("rfq_id");
CREATE INDEX "procurement_supplierrating_created_at_334b32c4" ON "procurement_supplierrating" ("created_at");
CREATE INDEX "procurement_supplierrating_company_id_84f5e353" ON "procurement_supplierrating" ("company_id");
CREATE INDEX "procurement_supplierrating_created_by_id_10f405c1" ON "procurement_supplierrating" ("created_by_id");
CREATE INDEX "procurement_supplierrating_purchase_order_id_48ad48db" ON "procurement_supplierrating" ("purchase_order_id");
CREATE INDEX "procurement_supplierrating_rated_by_id_e2797605" ON "procurement_supplierrating" ("rated_by_id");
CREATE INDEX "procurement_supplierrating_supplier_id_44f1325c" ON "procurement_supplierrating" ("supplier_id");
CREATE INDEX "procurement_vendorpayment_created_at_97d920f0" ON "procurement_vendorpayment" ("created_at");
CREATE INDEX "procurement_vendorpayment_number_da54d57a" ON "procurement_vendorpayment" ("number");
CREATE INDEX "procurement_vendorpayment_company_id_77826eed" ON "procurement_vendorpayment" ("company_id");
CREATE INDEX "procurement_vendorpayment_created_by_id_5e39f940" ON "procurement_vendorpayment" ("created_by_id");
CREATE INDEX "procurement_vendorpayment_journal_entry_id_68c24014" ON "procurement_vendorpayment" ("journal_entry_id");
CREATE INDEX "procurement_vendorpayment_purchase_order_id_daf7c631" ON "procurement_vendorpayment" ("purchase_order_id");
CREATE INDEX "procurement_vendorpayment_supplier_id_87b5939a" ON "procurement_vendorpayment" ("supplier_id");
CREATE INDEX "procurement_purchaseorder_created_at_3e300711" ON "procurement_purchaseorder" ("created_at");
CREATE INDEX "procurement_purchaseorder_number_edeec7c6" ON "procurement_purchaseorder" ("number");
CREATE INDEX "procurement_purchaseorder_status_62de44fa" ON "procurement_purchaseorder" ("status");
CREATE INDEX "procurement_purchaseorder_company_id_5670134d" ON "procurement_purchaseorder" ("company_id");
CREATE INDEX "procurement_purchaseorder_created_by_id_58e96062" ON "procurement_purchaseorder" ("created_by_id");
CREATE INDEX "procurement_purchaseorder_supplier_id_119eb9cd" ON "procurement_purchaseorder" ("supplier_id");
CREATE INDEX "procurement_purchaseorder_warehouse_id_dad83760" ON "procurement_purchaseorder" ("warehouse_id");
--
-- Create constraint uniq_grn_number_per_company on model goodsreceivednote
--
CREATE TABLE "new__procurement_goodsreceivednote" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "received_date" date NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "received_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, "purchase_order_id" bigint NOT NULL REFERENCES "procurement_purchaseorder" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_grn_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__procurement_goodsreceivednote" ("id", "created_at", "updated_at", "number", "received_date", "notes", "company_id", "created_by_id", "journal_entry_id", "received_by_id", "warehouse_id", "purchase_order_id") SELECT "id", "created_at", "updated_at", "number", "received_date", "notes", "company_id", "created_by_id", "journal_entry_id", "received_by_id", "warehouse_id", "purchase_order_id" FROM "procurement_goodsreceivednote";
DROP TABLE "procurement_goodsreceivednote";
ALTER TABLE "new__procurement_goodsreceivednote" RENAME TO "procurement_goodsreceivednote";
CREATE INDEX "procurement_goodsreceivednote_created_at_d7fb05d4" ON "procurement_goodsreceivednote" ("created_at");
CREATE INDEX "procurement_goodsreceivednote_number_ba06fafc" ON "procurement_goodsreceivednote" ("number");
CREATE INDEX "procurement_goodsreceivednote_company_id_eba4b939" ON "procurement_goodsreceivednote" ("company_id");
CREATE INDEX "procurement_goodsreceivednote_created_by_id_31d208e5" ON "procurement_goodsreceivednote" ("created_by_id");
CREATE INDEX "procurement_goodsreceivednote_journal_entry_id_61ee037a" ON "procurement_goodsreceivednote" ("journal_entry_id");
CREATE INDEX "procurement_goodsreceivednote_received_by_id_7144b54e" ON "procurement_goodsreceivednote" ("received_by_id");
CREATE INDEX "procurement_goodsreceivednote_warehouse_id_d20ebd84" ON "procurement_goodsreceivednote" ("warehouse_id");
CREATE INDEX "procurement_goodsreceivednote_purchase_order_id_be4fb741" ON "procurement_goodsreceivednote" ("purchase_order_id");
--
-- Create constraint uniq_rfq_number_per_company on model rfq
--
CREATE TABLE "new__procurement_rfq" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "title" varchar(180) NOT NULL, "description" text NOT NULL, "issue_date" date NOT NULL, "deadline" date NULL, "status" varchar(20) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "supplier_id" bigint NULL REFERENCES "suppliers_supplier" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_rfq_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__procurement_rfq" ("id", "created_at", "updated_at", "number", "title", "description", "issue_date", "deadline", "status", "company_id", "created_by_id", "supplier_id") SELECT "id", "created_at", "updated_at", "number", "title", "description", "issue_date", "deadline", "status", "company_id", "created_by_id", "supplier_id" FROM "procurement_rfq";
DROP TABLE "procurement_rfq";
ALTER TABLE "new__procurement_rfq" RENAME TO "procurement_rfq";
CREATE INDEX "procurement_rfq_created_at_89b80a78" ON "procurement_rfq" ("created_at");
CREATE INDEX "procurement_rfq_number_1330bdad" ON "procurement_rfq" ("number");
CREATE INDEX "procurement_rfq_company_id_bbd9f879" ON "procurement_rfq" ("company_id");
CREATE INDEX "procurement_rfq_created_by_id_49bf2954" ON "procurement_rfq" ("created_by_id");
CREATE INDEX "procurement_rfq_supplier_id_3a09d440" ON "procurement_rfq" ("supplier_id");
--
-- Create constraint uniq_vendor_payment_number_per_company on model vendorpayment
--
CREATE TABLE "new__procurement_vendorpayment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "payment_date" date NOT NULL, "amount" decimal NOT NULL, "method" varchar(20) NOT NULL, "reference" varchar(80) NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "purchase_order_id" bigint NULL REFERENCES "procurement_purchaseorder" ("id") DEFERRABLE INITIALLY DEFERRED, "supplier_id" bigint NOT NULL REFERENCES "suppliers_supplier" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_vendor_payment_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__procurement_vendorpayment" ("id", "created_at", "updated_at", "number", "payment_date", "amount", "method", "reference", "notes", "company_id", "created_by_id", "journal_entry_id", "purchase_order_id", "supplier_id") SELECT "id", "created_at", "updated_at", "number", "payment_date", "amount", "method", "reference", "notes", "company_id", "created_by_id", "journal_entry_id", "purchase_order_id", "supplier_id" FROM "procurement_vendorpayment";
DROP TABLE "procurement_vendorpayment";
ALTER TABLE "new__procurement_vendorpayment" RENAME TO "procurement_vendorpayment";
CREATE INDEX "procurement_vendorpayment_created_at_97d920f0" ON "procurement_vendorpayment" ("created_at");
CREATE INDEX "procurement_vendorpayment_number_da54d57a" ON "procurement_vendorpayment" ("number");
CREATE INDEX "procurement_vendorpayment_company_id_77826eed" ON "procurement_vendorpayment" ("company_id");
CREATE INDEX "procurement_vendorpayment_created_by_id_5e39f940" ON "procurement_vendorpayment" ("created_by_id");
CREATE INDEX "procurement_vendorpayment_journal_entry_id_68c24014" ON "procurement_vendorpayment" ("journal_entry_id");
CREATE INDEX "procurement_vendorpayment_purchase_order_id_daf7c631" ON "procurement_vendorpayment" ("purchase_order_id");
CREATE INDEX "procurement_vendorpayment_supplier_id_87b5939a" ON "procurement_vendorpayment" ("supplier_id");
COMMIT;
-- Migration: accounting.0001_initial
BEGIN;
--
-- Create model Account
--
CREATE TABLE "accounting_account" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "code" varchar(20) NOT NULL, "name" varchar(150) NOT NULL, "account_type" varchar(15) NOT NULL, "description" text NOT NULL, "is_active" bool NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "parent_id" bigint NULL REFERENCES "accounting_account" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Budget
--
CREATE TABLE "accounting_budget" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "start_date" date NOT NULL, "end_date" date NOT NULL, "amount" decimal NOT NULL, "notes" text NOT NULL, "account_id" bigint NOT NULL REFERENCES "accounting_account" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "fiscal_year_id" bigint NULL REFERENCES "company_fiscalyear" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model JournalEntry
--
CREATE TABLE "accounting_journalentry" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "date" date NOT NULL, "description" varchar(255) NOT NULL, "reference" varchar(80) NOT NULL, "source" varchar(20) NOT NULL, "status" varchar(10) NOT NULL, "posted_at" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "posted_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model JournalLine
--
CREATE TABLE "accounting_journalline" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "description" varchar(200) NOT NULL, "debit" decimal NOT NULL, "credit" decimal NOT NULL, "account_id" bigint NOT NULL REFERENCES "accounting_account" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_id" bigint NOT NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create constraint uniq_account_code_per_company on model account
--
CREATE TABLE "new__accounting_account" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "code" varchar(20) NOT NULL, "name" varchar(150) NOT NULL, "account_type" varchar(15) NOT NULL, "description" text NOT NULL, "is_active" bool NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "parent_id" bigint NULL REFERENCES "accounting_account" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_account_code_per_company" UNIQUE ("company_id", "code"));
INSERT INTO "new__accounting_account" ("id", "created_at", "updated_at", "code", "name", "account_type", "description", "is_active", "company_id", "created_by_id", "parent_id") SELECT "id", "created_at", "updated_at", "code", "name", "account_type", "description", "is_active", "company_id", "created_by_id", "parent_id" FROM "accounting_account";
DROP TABLE "accounting_account";
ALTER TABLE "new__accounting_account" RENAME TO "accounting_account";
CREATE INDEX "accounting_budget_created_at_25d5f89e" ON "accounting_budget" ("created_at");
CREATE INDEX "accounting_budget_account_id_e96937ec" ON "accounting_budget" ("account_id");
CREATE INDEX "accounting_budget_company_id_7f00dbae" ON "accounting_budget" ("company_id");
CREATE INDEX "accounting_budget_created_by_id_f93ffa33" ON "accounting_budget" ("created_by_id");
CREATE INDEX "accounting_budget_fiscal_year_id_4095c2fe" ON "accounting_budget" ("fiscal_year_id");
CREATE INDEX "accounting_journalentry_created_at_41fb3955" ON "accounting_journalentry" ("created_at");
CREATE INDEX "accounting_journalentry_number_ce081520" ON "accounting_journalentry" ("number");
CREATE INDEX "accounting_journalentry_status_20c767ba" ON "accounting_journalentry" ("status");
CREATE INDEX "accounting_journalentry_company_id_9e360981" ON "accounting_journalentry" ("company_id");
CREATE INDEX "accounting_journalentry_created_by_id_60f500e8" ON "accounting_journalentry" ("created_by_id");
CREATE INDEX "accounting_journalentry_posted_by_id_8150d0dc" ON "accounting_journalentry" ("posted_by_id");
CREATE INDEX "accounting_journalline_created_at_598b7c88" ON "accounting_journalline" ("created_at");
CREATE INDEX "accounting_journalline_account_id_2355bfed" ON "accounting_journalline" ("account_id");
CREATE INDEX "accounting_journalline_company_id_3b757c52" ON "accounting_journalline" ("company_id");
CREATE INDEX "accounting_journalline_created_by_id_51a7d1f0" ON "accounting_journalline" ("created_by_id");
CREATE INDEX "accounting_journalline_journal_id_9bc2a5f9" ON "accounting_journalline" ("journal_id");
CREATE INDEX "accounting_account_created_at_b1bec8ea" ON "accounting_account" ("created_at");
CREATE INDEX "accounting_account_company_id_6ef40338" ON "accounting_account" ("company_id");
CREATE INDEX "accounting_account_created_by_id_f992715e" ON "accounting_account" ("created_by_id");
CREATE INDEX "accounting_account_parent_id_b1e41435" ON "accounting_account" ("parent_id");
--
-- Create constraint uniq_journal_number_per_company on model journalentry
--
CREATE TABLE "new__accounting_journalentry" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "date" date NOT NULL, "description" varchar(255) NOT NULL, "reference" varchar(80) NOT NULL, "source" varchar(20) NOT NULL, "status" varchar(10) NOT NULL, "posted_at" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "posted_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_journal_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__accounting_journalentry" ("id", "created_at", "updated_at", "number", "date", "description", "reference", "source", "status", "posted_at", "company_id", "created_by_id", "posted_by_id") SELECT "id", "created_at", "updated_at", "number", "date", "description", "reference", "source", "status", "posted_at", "company_id", "created_by_id", "posted_by_id" FROM "accounting_journalentry";
DROP TABLE "accounting_journalentry";
ALTER TABLE "new__accounting_journalentry" RENAME TO "accounting_journalentry";
CREATE INDEX "accounting_journalentry_created_at_41fb3955" ON "accounting_journalentry" ("created_at");
CREATE INDEX "accounting_journalentry_number_ce081520" ON "accounting_journalentry" ("number");
CREATE INDEX "accounting_journalentry_status_20c767ba" ON "accounting_journalentry" ("status");
CREATE INDEX "accounting_journalentry_company_id_9e360981" ON "accounting_journalentry" ("company_id");
CREATE INDEX "accounting_journalentry_created_by_id_60f500e8" ON "accounting_journalentry" ("created_by_id");
CREATE INDEX "accounting_journalentry_posted_by_id_8150d0dc" ON "accounting_journalentry" ("posted_by_id");
COMMIT;
-- Migration: finance.0001_initial
BEGIN;
--
-- Create model BankAccount
--
CREATE TABLE "finance_bankaccount" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "account_number" varchar(60) NOT NULL, "bank_name" varchar(120) NOT NULL, "branch_name" varchar(120) NOT NULL, "currency" varchar(3) NOT NULL, "opening_balance" decimal NOT NULL, "is_active" bool NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "gl_account_id" bigint NULL REFERENCES "accounting_account" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model BankReconciliation
--
CREATE TABLE "finance_bankreconciliation" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "statement_date" date NOT NULL, "closing_balance" decimal NOT NULL, "book_balance" decimal NOT NULL, "difference" decimal NOT NULL, "status" varchar(20) NOT NULL, "notes" text NOT NULL, "bank_account_id" bigint NOT NULL REFERENCES "finance_bankaccount" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model ExpenseClaim
--
CREATE TABLE "finance_expenseclaim" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "title" varchar(180) NOT NULL, "category" varchar(20) NOT NULL, "amount" decimal NOT NULL, "expense_date" date NOT NULL, "description" text NOT NULL, "receipt" varchar(100) NULL, "status" varchar(20) NOT NULL, "approved_at" datetime NULL, "paid_at" datetime NULL, "approved_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_expense_claim_number_per_company" UNIQUE ("company_id", "number"));
CREATE INDEX "finance_bankaccount_created_at_4948a4c4" ON "finance_bankaccount" ("created_at");
CREATE INDEX "finance_bankaccount_company_id_c9686adb" ON "finance_bankaccount" ("company_id");
CREATE INDEX "finance_bankaccount_created_by_id_cd8062ad" ON "finance_bankaccount" ("created_by_id");
CREATE INDEX "finance_bankaccount_gl_account_id_8b5caaa0" ON "finance_bankaccount" ("gl_account_id");
CREATE INDEX "finance_bankreconciliation_created_at_2aeedff9" ON "finance_bankreconciliation" ("created_at");
CREATE INDEX "finance_bankreconciliation_bank_account_id_150013a8" ON "finance_bankreconciliation" ("bank_account_id");
CREATE INDEX "finance_bankreconciliation_company_id_e0bd12d4" ON "finance_bankreconciliation" ("company_id");
CREATE INDEX "finance_bankreconciliation_created_by_id_b9fe5c2e" ON "finance_bankreconciliation" ("created_by_id");
CREATE INDEX "finance_expenseclaim_created_at_02443b0d" ON "finance_expenseclaim" ("created_at");
CREATE INDEX "finance_expenseclaim_number_95afcaea" ON "finance_expenseclaim" ("number");
CREATE INDEX "finance_expenseclaim_status_e2ac67fa" ON "finance_expenseclaim" ("status");
CREATE INDEX "finance_expenseclaim_approved_by_id_177fb5ea" ON "finance_expenseclaim" ("approved_by_id");
CREATE INDEX "finance_expenseclaim_company_id_c09593c8" ON "finance_expenseclaim" ("company_id");
CREATE INDEX "finance_expenseclaim_created_by_id_b5e8dc57" ON "finance_expenseclaim" ("created_by_id");
CREATE INDEX "finance_expenseclaim_employee_id_ef4fe095" ON "finance_expenseclaim" ("employee_id");
CREATE INDEX "finance_expenseclaim_journal_entry_id_f4380d4e" ON "finance_expenseclaim" ("journal_entry_id");
COMMIT;
-- Migration: sales.0001_initial
BEGIN;
--
-- Create model CreditNote
--
CREATE TABLE "sales_creditnote" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "date" date NOT NULL, "reason" varchar(255) NOT NULL, "restock" bool NOT NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model CreditNoteItem
--
CREATE TABLE "sales_creditnoteitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "description" varchar(200) NOT NULL, "quantity" decimal NOT NULL, "unit_price" decimal NOT NULL, "tax_rate" decimal NOT NULL, "line_total" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "credit_note_id" bigint NOT NULL REFERENCES "sales_creditnote" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Quotation
--
CREATE TABLE "sales_quotation" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "date" date NOT NULL, "valid_until" date NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "notes" text NOT NULL, "terms" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NOT NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model QuotationItem
--
CREATE TABLE "sales_quotationitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "description" varchar(200) NOT NULL, "quantity" decimal NOT NULL, "unit_price" decimal NOT NULL, "discount_percent" decimal NOT NULL, "tax_rate" decimal NOT NULL, "line_total" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED, "quotation_id" bigint NOT NULL REFERENCES "sales_quotation" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model SalesInvoice
--
CREATE TABLE "sales_salesinvoice" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "invoice_date" date NOT NULL, "due_date" date NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "discount_amount" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "amount_paid" decimal NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model CustomerPayment
--
CREATE TABLE "sales_customerpayment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "payment_date" date NOT NULL, "amount" decimal NOT NULL, "method" varchar(20) NOT NULL, "reference" varchar(80) NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "invoice_id" bigint NULL REFERENCES "sales_salesinvoice" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Add field invoice to creditnote
--
CREATE TABLE "new__sales_creditnote" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "date" date NOT NULL, "reason" varchar(255) NOT NULL, "restock" bool NOT NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "invoice_id" bigint NOT NULL REFERENCES "sales_salesinvoice" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__sales_creditnote" ("id", "created_at", "updated_at", "number", "date", "reason", "restock", "status", "subtotal", "tax_amount", "total", "company_id", "created_by_id", "journal_entry_id", "invoice_id") SELECT "id", "created_at", "updated_at", "number", "date", "reason", "restock", "status", "subtotal", "tax_amount", "total", "company_id", "created_by_id", "journal_entry_id", NULL FROM "sales_creditnote";
DROP TABLE "sales_creditnote";
ALTER TABLE "new__sales_creditnote" RENAME TO "sales_creditnote";
CREATE INDEX "sales_creditnoteitem_created_at_43c45628" ON "sales_creditnoteitem" ("created_at");
CREATE INDEX "sales_creditnoteitem_company_id_7b0e5f83" ON "sales_creditnoteitem" ("company_id");
CREATE INDEX "sales_creditnoteitem_created_by_id_0c359bf1" ON "sales_creditnoteitem" ("created_by_id");
CREATE INDEX "sales_creditnoteitem_credit_note_id_0b3a454b" ON "sales_creditnoteitem" ("credit_note_id");
CREATE INDEX "sales_creditnoteitem_product_id_8c2d5b1a" ON "sales_creditnoteitem" ("product_id");
CREATE INDEX "sales_quotation_created_at_a422aba6" ON "sales_quotation" ("created_at");
CREATE INDEX "sales_quotation_number_e37744d1" ON "sales_quotation" ("number");
CREATE INDEX "sales_quotation_company_id_264b4c4a" ON "sales_quotation" ("company_id");
CREATE INDEX "sales_quotation_created_by_id_5281fe31" ON "sales_quotation" ("created_by_id");
CREATE INDEX "sales_quotation_customer_id_c1726d2a" ON "sales_quotation" ("customer_id");
CREATE INDEX "sales_quotationitem_created_at_d6b00fb3" ON "sales_quotationitem" ("created_at");
CREATE INDEX "sales_quotationitem_company_id_ecd5d102" ON "sales_quotationitem" ("company_id");
CREATE INDEX "sales_quotationitem_created_by_id_18ef5e0e" ON "sales_quotationitem" ("created_by_id");
CREATE INDEX "sales_quotationitem_product_id_ea4eb2cd" ON "sales_quotationitem" ("product_id");
CREATE INDEX "sales_quotationitem_quotation_id_5c195674" ON "sales_quotationitem" ("quotation_id");
CREATE INDEX "sales_salesinvoice_created_at_2e9e617e" ON "sales_salesinvoice" ("created_at");
CREATE INDEX "sales_salesinvoice_number_2c5fafe0" ON "sales_salesinvoice" ("number");
CREATE INDEX "sales_salesinvoice_status_4d372a61" ON "sales_salesinvoice" ("status");
CREATE INDEX "sales_salesinvoice_company_id_a879491f" ON "sales_salesinvoice" ("company_id");
CREATE INDEX "sales_salesinvoice_created_by_id_2980679a" ON "sales_salesinvoice" ("created_by_id");
CREATE INDEX "sales_salesinvoice_customer_id_5ba2c897" ON "sales_salesinvoice" ("customer_id");
CREATE INDEX "sales_salesinvoice_journal_entry_id_298e20a8" ON "sales_salesinvoice" ("journal_entry_id");
CREATE INDEX "sales_salesinvoice_warehouse_id_4adb20b0" ON "sales_salesinvoice" ("warehouse_id");
CREATE INDEX "sales_customerpayment_created_at_a4586657" ON "sales_customerpayment" ("created_at");
CREATE INDEX "sales_customerpayment_number_39f01ae6" ON "sales_customerpayment" ("number");
CREATE INDEX "sales_customerpayment_company_id_28a5df78" ON "sales_customerpayment" ("company_id");
CREATE INDEX "sales_customerpayment_created_by_id_026348fa" ON "sales_customerpayment" ("created_by_id");
CREATE INDEX "sales_customerpayment_customer_id_d29babf8" ON "sales_customerpayment" ("customer_id");
CREATE INDEX "sales_customerpayment_journal_entry_id_bcd79f26" ON "sales_customerpayment" ("journal_entry_id");
CREATE INDEX "sales_customerpayment_invoice_id_5ba1422d" ON "sales_customerpayment" ("invoice_id");
CREATE INDEX "sales_creditnote_created_at_25772066" ON "sales_creditnote" ("created_at");
CREATE INDEX "sales_creditnote_number_0d2a0569" ON "sales_creditnote" ("number");
CREATE INDEX "sales_creditnote_company_id_eeca9f69" ON "sales_creditnote" ("company_id");
CREATE INDEX "sales_creditnote_created_by_id_3ec2272d" ON "sales_creditnote" ("created_by_id");
CREATE INDEX "sales_creditnote_journal_entry_id_b42edaca" ON "sales_creditnote" ("journal_entry_id");
CREATE INDEX "sales_creditnote_invoice_id_f3237fbf" ON "sales_creditnote" ("invoice_id");
--
-- Create model SalesInvoiceItem
--
CREATE TABLE "sales_salesinvoiceitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "description" varchar(200) NOT NULL, "quantity" decimal NOT NULL, "unit_price" decimal NOT NULL, "discount_percent" decimal NOT NULL, "tax_rate" decimal NOT NULL, "line_total" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "invoice_id" bigint NOT NULL REFERENCES "sales_salesinvoice" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model SalesOrder
--
CREATE TABLE "sales_salesorder" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "order_date" date NOT NULL, "delivery_date" date NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NOT NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "quotation_id" bigint NULL REFERENCES "sales_quotation" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Add field sales_order to salesinvoice
--
ALTER TABLE "sales_salesinvoice" ADD COLUMN "sales_order_id" bigint NULL REFERENCES "sales_salesorder" ("id") DEFERRABLE INITIALLY DEFERRED;
--
-- Create model SalesOrderItem
--
CREATE TABLE "sales_salesorderitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "description" varchar(200) NOT NULL, "quantity" decimal NOT NULL, "unit_price" decimal NOT NULL, "discount_percent" decimal NOT NULL, "tax_rate" decimal NOT NULL, "line_total" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "order_id" bigint NOT NULL REFERENCES "sales_salesorder" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create constraint uniq_quotation_number_per_company on model quotation
--
CREATE TABLE "new__sales_quotation" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "date" date NOT NULL, "valid_until" date NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "notes" text NOT NULL, "terms" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NOT NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_quotation_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__sales_quotation" ("id", "created_at", "updated_at", "number", "date", "valid_until", "status", "subtotal", "tax_amount", "total", "notes", "terms", "company_id", "created_by_id", "customer_id") SELECT "id", "created_at", "updated_at", "number", "date", "valid_until", "status", "subtotal", "tax_amount", "total", "notes", "terms", "company_id", "created_by_id", "customer_id" FROM "sales_quotation";
DROP TABLE "sales_quotation";
ALTER TABLE "new__sales_quotation" RENAME TO "sales_quotation";
CREATE INDEX "sales_salesinvoiceitem_created_at_0edb5e32" ON "sales_salesinvoiceitem" ("created_at");
CREATE INDEX "sales_salesinvoiceitem_company_id_5681de78" ON "sales_salesinvoiceitem" ("company_id");
CREATE INDEX "sales_salesinvoiceitem_created_by_id_23d5408a" ON "sales_salesinvoiceitem" ("created_by_id");
CREATE INDEX "sales_salesinvoiceitem_invoice_id_885fc8ce" ON "sales_salesinvoiceitem" ("invoice_id");
CREATE INDEX "sales_salesinvoiceitem_product_id_773e7210" ON "sales_salesinvoiceitem" ("product_id");
CREATE INDEX "sales_salesorder_created_at_132b49ba" ON "sales_salesorder" ("created_at");
CREATE INDEX "sales_salesorder_number_4f11eaa9" ON "sales_salesorder" ("number");
CREATE INDEX "sales_salesorder_company_id_224d4587" ON "sales_salesorder" ("company_id");
CREATE INDEX "sales_salesorder_created_by_id_0700fb7b" ON "sales_salesorder" ("created_by_id");
CREATE INDEX "sales_salesorder_customer_id_e8577187" ON "sales_salesorder" ("customer_id");
CREATE INDEX "sales_salesorder_quotation_id_2baab49a" ON "sales_salesorder" ("quotation_id");
CREATE INDEX "sales_salesorder_warehouse_id_b03f5f4c" ON "sales_salesorder" ("warehouse_id");
CREATE INDEX "sales_salesinvoice_sales_order_id_2bc957c9" ON "sales_salesinvoice" ("sales_order_id");
CREATE INDEX "sales_salesorderitem_created_at_b69abae9" ON "sales_salesorderitem" ("created_at");
CREATE INDEX "sales_salesorderitem_company_id_291aeb0c" ON "sales_salesorderitem" ("company_id");
CREATE INDEX "sales_salesorderitem_created_by_id_fd2c491f" ON "sales_salesorderitem" ("created_by_id");
CREATE INDEX "sales_salesorderitem_order_id_51c29b8a" ON "sales_salesorderitem" ("order_id");
CREATE INDEX "sales_salesorderitem_product_id_75dab6e4" ON "sales_salesorderitem" ("product_id");
CREATE INDEX "sales_quotation_created_at_a422aba6" ON "sales_quotation" ("created_at");
CREATE INDEX "sales_quotation_number_e37744d1" ON "sales_quotation" ("number");
CREATE INDEX "sales_quotation_company_id_264b4c4a" ON "sales_quotation" ("company_id");
CREATE INDEX "sales_quotation_created_by_id_5281fe31" ON "sales_quotation" ("created_by_id");
CREATE INDEX "sales_quotation_customer_id_c1726d2a" ON "sales_quotation" ("customer_id");
--
-- Create constraint uniq_customer_payment_number_per_company on model customerpayment
--
CREATE TABLE "new__sales_customerpayment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "payment_date" date NOT NULL, "amount" decimal NOT NULL, "method" varchar(20) NOT NULL, "reference" varchar(80) NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "invoice_id" bigint NULL REFERENCES "sales_salesinvoice" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_customer_payment_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__sales_customerpayment" ("id", "created_at", "updated_at", "number", "payment_date", "amount", "method", "reference", "notes", "company_id", "created_by_id", "customer_id", "journal_entry_id", "invoice_id") SELECT "id", "created_at", "updated_at", "number", "payment_date", "amount", "method", "reference", "notes", "company_id", "created_by_id", "customer_id", "journal_entry_id", "invoice_id" FROM "sales_customerpayment";
DROP TABLE "sales_customerpayment";
ALTER TABLE "new__sales_customerpayment" RENAME TO "sales_customerpayment";
CREATE INDEX "sales_customerpayment_created_at_a4586657" ON "sales_customerpayment" ("created_at");
CREATE INDEX "sales_customerpayment_number_39f01ae6" ON "sales_customerpayment" ("number");
CREATE INDEX "sales_customerpayment_company_id_28a5df78" ON "sales_customerpayment" ("company_id");
CREATE INDEX "sales_customerpayment_created_by_id_026348fa" ON "sales_customerpayment" ("created_by_id");
CREATE INDEX "sales_customerpayment_customer_id_d29babf8" ON "sales_customerpayment" ("customer_id");
CREATE INDEX "sales_customerpayment_journal_entry_id_bcd79f26" ON "sales_customerpayment" ("journal_entry_id");
CREATE INDEX "sales_customerpayment_invoice_id_5ba1422d" ON "sales_customerpayment" ("invoice_id");
--
-- Create constraint uniq_credit_note_number_per_company on model creditnote
--
CREATE TABLE "new__sales_creditnote" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "date" date NOT NULL, "reason" varchar(255) NOT NULL, "restock" bool NOT NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "invoice_id" bigint NOT NULL REFERENCES "sales_salesinvoice" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_credit_note_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__sales_creditnote" ("id", "created_at", "updated_at", "number", "date", "reason", "restock", "status", "subtotal", "tax_amount", "total", "company_id", "created_by_id", "journal_entry_id", "invoice_id") SELECT "id", "created_at", "updated_at", "number", "date", "reason", "restock", "status", "subtotal", "tax_amount", "total", "company_id", "created_by_id", "journal_entry_id", "invoice_id" FROM "sales_creditnote";
DROP TABLE "sales_creditnote";
ALTER TABLE "new__sales_creditnote" RENAME TO "sales_creditnote";
CREATE INDEX "sales_creditnote_created_at_25772066" ON "sales_creditnote" ("created_at");
CREATE INDEX "sales_creditnote_number_0d2a0569" ON "sales_creditnote" ("number");
CREATE INDEX "sales_creditnote_company_id_eeca9f69" ON "sales_creditnote" ("company_id");
CREATE INDEX "sales_creditnote_created_by_id_3ec2272d" ON "sales_creditnote" ("created_by_id");
CREATE INDEX "sales_creditnote_journal_entry_id_b42edaca" ON "sales_creditnote" ("journal_entry_id");
CREATE INDEX "sales_creditnote_invoice_id_f3237fbf" ON "sales_creditnote" ("invoice_id");
--
-- Create constraint uniq_sales_order_number_per_company on model salesorder
--
CREATE TABLE "new__sales_salesorder" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "order_date" date NOT NULL, "delivery_date" date NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NOT NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "quotation_id" bigint NULL REFERENCES "sales_quotation" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_sales_order_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__sales_salesorder" ("id", "created_at", "updated_at", "number", "order_date", "delivery_date", "status", "subtotal", "tax_amount", "total", "notes", "company_id", "created_by_id", "customer_id", "quotation_id", "warehouse_id") SELECT "id", "created_at", "updated_at", "number", "order_date", "delivery_date", "status", "subtotal", "tax_amount", "total", "notes", "company_id", "created_by_id", "customer_id", "quotation_id", "warehouse_id" FROM "sales_salesorder";
DROP TABLE "sales_salesorder";
ALTER TABLE "new__sales_salesorder" RENAME TO "sales_salesorder";
CREATE INDEX "sales_salesorder_created_at_132b49ba" ON "sales_salesorder" ("created_at");
CREATE INDEX "sales_salesorder_number_4f11eaa9" ON "sales_salesorder" ("number");
CREATE INDEX "sales_salesorder_company_id_224d4587" ON "sales_salesorder" ("company_id");
CREATE INDEX "sales_salesorder_created_by_id_0700fb7b" ON "sales_salesorder" ("created_by_id");
CREATE INDEX "sales_salesorder_customer_id_e8577187" ON "sales_salesorder" ("customer_id");
CREATE INDEX "sales_salesorder_quotation_id_2baab49a" ON "sales_salesorder" ("quotation_id");
CREATE INDEX "sales_salesorder_warehouse_id_b03f5f4c" ON "sales_salesorder" ("warehouse_id");
--
-- Create constraint uniq_sales_invoice_number_per_company on model salesinvoice
--
CREATE TABLE "new__sales_salesinvoice" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "invoice_date" date NOT NULL, "due_date" date NULL, "status" varchar(20) NOT NULL, "subtotal" decimal NOT NULL, "discount_amount" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "amount_paid" decimal NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, "sales_order_id" bigint NULL REFERENCES "sales_salesorder" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_sales_invoice_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__sales_salesinvoice" ("id", "created_at", "updated_at", "number", "invoice_date", "due_date", "status", "subtotal", "discount_amount", "tax_amount", "total", "amount_paid", "notes", "company_id", "created_by_id", "customer_id", "journal_entry_id", "warehouse_id", "sales_order_id") SELECT "id", "created_at", "updated_at", "number", "invoice_date", "due_date", "status", "subtotal", "discount_amount", "tax_amount", "total", "amount_paid", "notes", "company_id", "created_by_id", "customer_id", "journal_entry_id", "warehouse_id", "sales_order_id" FROM "sales_salesinvoice";
DROP TABLE "sales_salesinvoice";
ALTER TABLE "new__sales_salesinvoice" RENAME TO "sales_salesinvoice";
CREATE INDEX "sales_salesinvoice_created_at_2e9e617e" ON "sales_salesinvoice" ("created_at");
CREATE INDEX "sales_salesinvoice_number_2c5fafe0" ON "sales_salesinvoice" ("number");
CREATE INDEX "sales_salesinvoice_status_4d372a61" ON "sales_salesinvoice" ("status");
CREATE INDEX "sales_salesinvoice_company_id_a879491f" ON "sales_salesinvoice" ("company_id");
CREATE INDEX "sales_salesinvoice_created_by_id_2980679a" ON "sales_salesinvoice" ("created_by_id");
CREATE INDEX "sales_salesinvoice_customer_id_5ba2c897" ON "sales_salesinvoice" ("customer_id");
CREATE INDEX "sales_salesinvoice_journal_entry_id_298e20a8" ON "sales_salesinvoice" ("journal_entry_id");
CREATE INDEX "sales_salesinvoice_warehouse_id_4adb20b0" ON "sales_salesinvoice" ("warehouse_id");
CREATE INDEX "sales_salesinvoice_sales_order_id_2bc957c9" ON "sales_salesinvoice" ("sales_order_id");
COMMIT;
-- Migration: pos.0001_initial
BEGIN;
--
-- Create model PosOrder
--
CREATE TABLE "pos_posorder" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "payment_method" varchar(20) NOT NULL, "amount_tendered" decimal NOT NULL, "change_amount" decimal NOT NULL, "status" varchar(20) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "invoice_id" bigint NULL REFERENCES "sales_salesinvoice" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model PosOrderItem
--
CREATE TABLE "pos_posorderitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "quantity" decimal NOT NULL, "unit_price" decimal NOT NULL, "line_total" decimal NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "order_id" bigint NOT NULL REFERENCES "pos_posorder" ("id") DEFERRABLE INITIALLY DEFERRED, "product_id" bigint NOT NULL REFERENCES "inventory_product" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model PosSession
--
CREATE TABLE "pos_possession" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "opening_float" decimal NOT NULL, "expected_cash" decimal NOT NULL, "closing_cash" decimal NULL, "status" varchar(10) NOT NULL, "opened_at" datetime NOT NULL, "closed_at" datetime NULL, "notes" varchar(250) NOT NULL, "cashier_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Add field session to posorder
--
CREATE TABLE "new__pos_posorder" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "payment_method" varchar(20) NOT NULL, "amount_tendered" decimal NOT NULL, "change_amount" decimal NOT NULL, "status" varchar(20) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "invoice_id" bigint NULL REFERENCES "sales_salesinvoice" ("id") DEFERRABLE INITIALLY DEFERRED, "session_id" bigint NOT NULL REFERENCES "pos_possession" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__pos_posorder" ("id", "created_at", "updated_at", "number", "subtotal", "tax_amount", "total", "payment_method", "amount_tendered", "change_amount", "status", "company_id", "created_by_id", "customer_id", "invoice_id", "session_id") SELECT "id", "created_at", "updated_at", "number", "subtotal", "tax_amount", "total", "payment_method", "amount_tendered", "change_amount", "status", "company_id", "created_by_id", "customer_id", "invoice_id", NULL FROM "pos_posorder";
DROP TABLE "pos_posorder";
ALTER TABLE "new__pos_posorder" RENAME TO "pos_posorder";
CREATE INDEX "pos_posorderitem_created_at_1b4bc518" ON "pos_posorderitem" ("created_at");
CREATE INDEX "pos_posorderitem_company_id_da26e59a" ON "pos_posorderitem" ("company_id");
CREATE INDEX "pos_posorderitem_created_by_id_32f0a1b9" ON "pos_posorderitem" ("created_by_id");
CREATE INDEX "pos_posorderitem_order_id_1fdb307d" ON "pos_posorderitem" ("order_id");
CREATE INDEX "pos_posorderitem_product_id_927e18dd" ON "pos_posorderitem" ("product_id");
CREATE INDEX "pos_possession_created_at_2a9d95f1" ON "pos_possession" ("created_at");
CREATE INDEX "pos_possession_number_d72c04b0" ON "pos_possession" ("number");
CREATE INDEX "pos_possession_status_bb68724f" ON "pos_possession" ("status");
CREATE INDEX "pos_possession_cashier_id_401e284f" ON "pos_possession" ("cashier_id");
CREATE INDEX "pos_possession_company_id_d93f17ea" ON "pos_possession" ("company_id");
CREATE INDEX "pos_possession_created_by_id_6b95bbab" ON "pos_possession" ("created_by_id");
CREATE INDEX "pos_possession_warehouse_id_d37efe92" ON "pos_possession" ("warehouse_id");
CREATE INDEX "pos_posorder_created_at_a741ff50" ON "pos_posorder" ("created_at");
CREATE INDEX "pos_posorder_number_feb9d950" ON "pos_posorder" ("number");
CREATE INDEX "pos_posorder_company_id_1c644be3" ON "pos_posorder" ("company_id");
CREATE INDEX "pos_posorder_created_by_id_bd1bf082" ON "pos_posorder" ("created_by_id");
CREATE INDEX "pos_posorder_customer_id_3e7e20e4" ON "pos_posorder" ("customer_id");
CREATE INDEX "pos_posorder_invoice_id_4b430a9c" ON "pos_posorder" ("invoice_id");
CREATE INDEX "pos_posorder_session_id_0321445d" ON "pos_posorder" ("session_id");
--
-- Create constraint uniq_pos_session_number_per_company on model possession
--
CREATE TABLE "new__pos_possession" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "opening_float" decimal NOT NULL, "expected_cash" decimal NOT NULL, "closing_cash" decimal NULL, "status" varchar(10) NOT NULL, "opened_at" datetime NOT NULL, "closed_at" datetime NULL, "notes" varchar(250) NOT NULL, "cashier_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "warehouse_id" bigint NOT NULL REFERENCES "warehouse_warehouse" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_pos_session_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__pos_possession" ("id", "created_at", "updated_at", "number", "opening_float", "expected_cash", "closing_cash", "status", "opened_at", "closed_at", "notes", "cashier_id", "company_id", "created_by_id", "warehouse_id") SELECT "id", "created_at", "updated_at", "number", "opening_float", "expected_cash", "closing_cash", "status", "opened_at", "closed_at", "notes", "cashier_id", "company_id", "created_by_id", "warehouse_id" FROM "pos_possession";
DROP TABLE "pos_possession";
ALTER TABLE "new__pos_possession" RENAME TO "pos_possession";
CREATE INDEX "pos_possession_created_at_2a9d95f1" ON "pos_possession" ("created_at");
CREATE INDEX "pos_possession_number_d72c04b0" ON "pos_possession" ("number");
CREATE INDEX "pos_possession_status_bb68724f" ON "pos_possession" ("status");
CREATE INDEX "pos_possession_cashier_id_401e284f" ON "pos_possession" ("cashier_id");
CREATE INDEX "pos_possession_company_id_d93f17ea" ON "pos_possession" ("company_id");
CREATE INDEX "pos_possession_created_by_id_6b95bbab" ON "pos_possession" ("created_by_id");
CREATE INDEX "pos_possession_warehouse_id_d37efe92" ON "pos_possession" ("warehouse_id");
--
-- Create constraint uniq_pos_order_number_per_company on model posorder
--
CREATE TABLE "new__pos_posorder" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "subtotal" decimal NOT NULL, "tax_amount" decimal NOT NULL, "total" decimal NOT NULL, "payment_method" varchar(20) NOT NULL, "amount_tendered" decimal NOT NULL, "change_amount" decimal NOT NULL, "status" varchar(20) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "invoice_id" bigint NULL REFERENCES "sales_salesinvoice" ("id") DEFERRABLE INITIALLY DEFERRED, "session_id" bigint NOT NULL REFERENCES "pos_possession" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_pos_order_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__pos_posorder" ("id", "created_at", "updated_at", "number", "subtotal", "tax_amount", "total", "payment_method", "amount_tendered", "change_amount", "status", "company_id", "created_by_id", "customer_id", "invoice_id", "session_id") SELECT "id", "created_at", "updated_at", "number", "subtotal", "tax_amount", "total", "payment_method", "amount_tendered", "change_amount", "status", "company_id", "created_by_id", "customer_id", "invoice_id", "session_id" FROM "pos_posorder";
DROP TABLE "pos_posorder";
ALTER TABLE "new__pos_posorder" RENAME TO "pos_posorder";
CREATE INDEX "pos_posorder_created_at_a741ff50" ON "pos_posorder" ("created_at");
CREATE INDEX "pos_posorder_number_feb9d950" ON "pos_posorder" ("number");
CREATE INDEX "pos_posorder_company_id_1c644be3" ON "pos_posorder" ("company_id");
CREATE INDEX "pos_posorder_created_by_id_bd1bf082" ON "pos_posorder" ("created_by_id");
CREATE INDEX "pos_posorder_customer_id_3e7e20e4" ON "pos_posorder" ("customer_id");
CREATE INDEX "pos_posorder_invoice_id_4b430a9c" ON "pos_posorder" ("invoice_id");
CREATE INDEX "pos_posorder_session_id_0321445d" ON "pos_posorder" ("session_id");
COMMIT;
-- Migration: projects.0001_initial
BEGIN;
--
-- Create model Project
--
CREATE TABLE "projects_project" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(180) NOT NULL, "code" varchar(30) NOT NULL, "description" text NOT NULL, "manager_name" varchar(150) NOT NULL, "start_date" date NOT NULL, "end_date" date NULL, "budget" decimal NOT NULL, "status" varchar(20) NOT NULL, "progress" smallint unsigned NOT NULL CHECK ("progress" >= 0), "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "customers_customer" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Milestone
--
CREATE TABLE "projects_milestone" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(180) NOT NULL, "due_date" date NULL, "status" varchar(20) NOT NULL, "description" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "project_id" bigint NOT NULL REFERENCES "projects_project" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model ProjectComment
--
CREATE TABLE "projects_projectcomment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "body" text NOT NULL, "author_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "project_id" bigint NOT NULL REFERENCES "projects_project" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model ProjectExpense
--
CREATE TABLE "projects_projectexpense" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "title" varchar(180) NOT NULL, "category" varchar(60) NOT NULL, "amount" decimal NOT NULL, "date" date NOT NULL, "notes" text NOT NULL, "receipt" varchar(100) NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "project_id" bigint NOT NULL REFERENCES "projects_project" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model ProjectTask
--
CREATE TABLE "projects_projecttask" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "title" varchar(180) NOT NULL, "description" text NOT NULL, "status" varchar(20) NOT NULL, "priority" varchar(10) NOT NULL, "start_date" date NULL, "due_date" date NULL, "estimated_hours" decimal NOT NULL, "progress" smallint unsigned NOT NULL CHECK ("progress" >= 0), "assigned_to_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "milestone_id" bigint NULL REFERENCES "projects_milestone" ("id") DEFERRABLE INITIALLY DEFERRED, "project_id" bigint NOT NULL REFERENCES "projects_project" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model TimeEntry
--
CREATE TABLE "projects_timeentry" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "date" date NOT NULL, "hours" decimal NOT NULL, "description" varchar(250) NOT NULL, "billable" bool NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "project_id" bigint NOT NULL REFERENCES "projects_project" ("id") DEFERRABLE INITIALLY DEFERRED, "task_id" bigint NULL REFERENCES "projects_projecttask" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "projects_project_created_at_b0d9c9b8" ON "projects_project" ("created_at");
CREATE INDEX "projects_project_code_4fdb104e" ON "projects_project" ("code");
CREATE INDEX "projects_project_status_cd38b7dc" ON "projects_project" ("status");
CREATE INDEX "projects_project_company_id_66b5c58b" ON "projects_project" ("company_id");
CREATE INDEX "projects_project_created_by_id_c49d7b6d" ON "projects_project" ("created_by_id");
CREATE INDEX "projects_project_customer_id_731c79d1" ON "projects_project" ("customer_id");
CREATE INDEX "projects_milestone_created_at_0b8a30de" ON "projects_milestone" ("created_at");
CREATE INDEX "projects_milestone_company_id_62147dda" ON "projects_milestone" ("company_id");
CREATE INDEX "projects_milestone_created_by_id_712f7eac" ON "projects_milestone" ("created_by_id");
CREATE INDEX "projects_milestone_project_id_eb7f7808" ON "projects_milestone" ("project_id");
CREATE INDEX "projects_projectcomment_created_at_6e575e5f" ON "projects_projectcomment" ("created_at");
CREATE INDEX "projects_projectcomment_author_id_27b06e46" ON "projects_projectcomment" ("author_id");
CREATE INDEX "projects_projectcomment_company_id_ffb58e64" ON "projects_projectcomment" ("company_id");
CREATE INDEX "projects_projectcomment_created_by_id_b47dedfe" ON "projects_projectcomment" ("created_by_id");
CREATE INDEX "projects_projectcomment_project_id_c9cb523e" ON "projects_projectcomment" ("project_id");
CREATE INDEX "projects_projectexpense_created_at_16ff42d0" ON "projects_projectexpense" ("created_at");
CREATE INDEX "projects_projectexpense_company_id_af61bc99" ON "projects_projectexpense" ("company_id");
CREATE INDEX "projects_projectexpense_created_by_id_49123dff" ON "projects_projectexpense" ("created_by_id");
CREATE INDEX "projects_projectexpense_project_id_d1ea1ba9" ON "projects_projectexpense" ("project_id");
CREATE INDEX "projects_projecttask_created_at_abd1d68d" ON "projects_projecttask" ("created_at");
CREATE INDEX "projects_projecttask_status_f8e25204" ON "projects_projecttask" ("status");
CREATE INDEX "projects_projecttask_assigned_to_id_41e5355b" ON "projects_projecttask" ("assigned_to_id");
CREATE INDEX "projects_projecttask_company_id_e6fcc36a" ON "projects_projecttask" ("company_id");
CREATE INDEX "projects_projecttask_created_by_id_cb01db57" ON "projects_projecttask" ("created_by_id");
CREATE INDEX "projects_projecttask_milestone_id_469b0c1a" ON "projects_projecttask" ("milestone_id");
CREATE INDEX "projects_projecttask_project_id_c579add0" ON "projects_projecttask" ("project_id");
CREATE INDEX "projects_timeentry_created_at_6028535d" ON "projects_timeentry" ("created_at");
CREATE INDEX "projects_timeentry_company_id_d5998985" ON "projects_timeentry" ("company_id");
CREATE INDEX "projects_timeentry_created_by_id_924f12ae" ON "projects_timeentry" ("created_by_id");
CREATE INDEX "projects_timeentry_employee_id_703fc139" ON "projects_timeentry" ("employee_id");
CREATE INDEX "projects_timeentry_project_id_c25e49db" ON "projects_timeentry" ("project_id");
CREATE INDEX "projects_timeentry_task_id_43bcdef0" ON "projects_timeentry" ("task_id");
CREATE INDEX "projects_timeentry_user_id_2f30b103" ON "projects_timeentry" ("user_id");
COMMIT;
-- Migration: helpdesk.0001_initial
BEGIN;
--
-- Create model SlaPolicy
--
CREATE TABLE "helpdesk_slapolicy" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "priority" varchar(10) NOT NULL, "response_hours" integer unsigned NOT NULL CHECK ("response_hours" >= 0), "resolution_hours" integer unsigned NOT NULL CHECK ("resolution_hours" >= 0), "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model TicketCategory
--
CREATE TABLE "helpdesk_ticketcategory" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(100) NOT NULL, "description" text NOT NULL, "default_priority" varchar(10) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Ticket
--
CREATE TABLE "helpdesk_ticket" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "subject" varchar(200) NOT NULL, "description" text NOT NULL, "requester_name" varchar(150) NOT NULL, "requester_email" varchar(254) NOT NULL, "priority" varchar(10) NOT NULL, "status" varchar(20) NOT NULL, "due_at" datetime NULL, "resolved_at" datetime NULL, "attachment" varchar(100) NULL, "assigned_to_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "requester_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "sla_id" bigint NULL REFERENCES "helpdesk_slapolicy" ("id") DEFERRABLE INITIALLY DEFERRED, "category_id" bigint NULL REFERENCES "helpdesk_ticketcategory" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model TicketReply
--
CREATE TABLE "helpdesk_ticketreply" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "body" text NOT NULL, "is_internal" bool NOT NULL, "attachment" varchar(100) NULL, "author_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "ticket_id" bigint NOT NULL REFERENCES "helpdesk_ticket" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create constraint uniq_ticket_number_per_company on model ticket
--
CREATE TABLE "new__helpdesk_ticket" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "number" varchar(30) NOT NULL, "subject" varchar(200) NOT NULL, "description" text NOT NULL, "requester_name" varchar(150) NOT NULL, "requester_email" varchar(254) NOT NULL, "priority" varchar(10) NOT NULL, "status" varchar(20) NOT NULL, "due_at" datetime NULL, "resolved_at" datetime NULL, "attachment" varchar(100) NULL, "assigned_to_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "requester_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "sla_id" bigint NULL REFERENCES "helpdesk_slapolicy" ("id") DEFERRABLE INITIALLY DEFERRED, "category_id" bigint NULL REFERENCES "helpdesk_ticketcategory" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_ticket_number_per_company" UNIQUE ("company_id", "number"));
INSERT INTO "new__helpdesk_ticket" ("id", "created_at", "updated_at", "number", "subject", "description", "requester_name", "requester_email", "priority", "status", "due_at", "resolved_at", "attachment", "assigned_to_id", "company_id", "created_by_id", "requester_id", "sla_id", "category_id") SELECT "id", "created_at", "updated_at", "number", "subject", "description", "requester_name", "requester_email", "priority", "status", "due_at", "resolved_at", "attachment", "assigned_to_id", "company_id", "created_by_id", "requester_id", "sla_id", "category_id" FROM "helpdesk_ticket";
DROP TABLE "helpdesk_ticket";
ALTER TABLE "new__helpdesk_ticket" RENAME TO "helpdesk_ticket";
CREATE INDEX "helpdesk_slapolicy_created_at_c437062d" ON "helpdesk_slapolicy" ("created_at");
CREATE INDEX "helpdesk_slapolicy_company_id_1927287a" ON "helpdesk_slapolicy" ("company_id");
CREATE INDEX "helpdesk_slapolicy_created_by_id_5b4734b8" ON "helpdesk_slapolicy" ("created_by_id");
CREATE INDEX "helpdesk_ticketcategory_created_at_a38ad8c4" ON "helpdesk_ticketcategory" ("created_at");
CREATE INDEX "helpdesk_ticketcategory_company_id_0dd1d5cd" ON "helpdesk_ticketcategory" ("company_id");
CREATE INDEX "helpdesk_ticketcategory_created_by_id_d87a2916" ON "helpdesk_ticketcategory" ("created_by_id");
CREATE INDEX "helpdesk_ticketreply_created_at_fa360a53" ON "helpdesk_ticketreply" ("created_at");
CREATE INDEX "helpdesk_ticketreply_author_id_1fcb345a" ON "helpdesk_ticketreply" ("author_id");
CREATE INDEX "helpdesk_ticketreply_company_id_1947ef43" ON "helpdesk_ticketreply" ("company_id");
CREATE INDEX "helpdesk_ticketreply_created_by_id_4cd4601b" ON "helpdesk_ticketreply" ("created_by_id");
CREATE INDEX "helpdesk_ticketreply_ticket_id_2fb8c149" ON "helpdesk_ticketreply" ("ticket_id");
CREATE INDEX "helpdesk_ticket_created_at_cd770843" ON "helpdesk_ticket" ("created_at");
CREATE INDEX "helpdesk_ticket_number_19285b55" ON "helpdesk_ticket" ("number");
CREATE INDEX "helpdesk_ticket_status_d9beeff6" ON "helpdesk_ticket" ("status");
CREATE INDEX "helpdesk_ticket_assigned_to_id_0716992e" ON "helpdesk_ticket" ("assigned_to_id");
CREATE INDEX "helpdesk_ticket_company_id_e7b6d22c" ON "helpdesk_ticket" ("company_id");
CREATE INDEX "helpdesk_ticket_created_by_id_d27fab9b" ON "helpdesk_ticket" ("created_by_id");
CREATE INDEX "helpdesk_ticket_requester_id_5facb4dc" ON "helpdesk_ticket" ("requester_id");
CREATE INDEX "helpdesk_ticket_sla_id_24f92f1d" ON "helpdesk_ticket" ("sla_id");
CREATE INDEX "helpdesk_ticket_category_id_f691e911" ON "helpdesk_ticket" ("category_id");
COMMIT;
-- Migration: assets.0001_initial
BEGIN;
--
-- Create model Asset
--
CREATE TABLE "assets_asset" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "code" varchar(30) NOT NULL, "name" varchar(180) NOT NULL, "serial_number" varchar(100) NOT NULL, "purchase_date" date NULL, "purchase_cost" decimal NOT NULL, "salvage_value" decimal NOT NULL, "current_value" decimal NOT NULL, "location" varchar(150) NOT NULL, "status" varchar(20) NOT NULL, "warranty_expiry" date NULL, "notes" text NOT NULL, "image" varchar(100) NULL, "assigned_to_id" bigint NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model AssetAssignment
--
CREATE TABLE "assets_assetassignment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "assigned_date" date NOT NULL, "returned_date" date NULL, "condition_on_return" varchar(200) NOT NULL, "notes" text NOT NULL, "asset_id" bigint NOT NULL REFERENCES "assets_asset" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NOT NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model AssetCategory
--
CREATE TABLE "assets_assetcategory" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "description" text NOT NULL, "depreciation_rate" decimal NOT NULL, "useful_life_years" integer unsigned NOT NULL CHECK ("useful_life_years" >= 0), "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Add field category to asset
--
ALTER TABLE "assets_asset" ADD COLUMN "category_id" bigint NULL REFERENCES "assets_assetcategory" ("id") DEFERRABLE INITIALLY DEFERRED;
--
-- Create model AssetHistory
--
CREATE TABLE "assets_assethistory" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "action" varchar(60) NOT NULL, "description" varchar(255) NOT NULL, "performed_at" datetime NOT NULL, "asset_id" bigint NOT NULL REFERENCES "assets_asset" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "performed_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model AssetMaintenance
--
CREATE TABLE "assets_assetmaintenance" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "maintenance_date" date NOT NULL, "description" text NOT NULL, "cost" decimal NOT NULL, "vendor" varchar(150) NOT NULL, "status" varchar(20) NOT NULL, "next_due_date" date NULL, "asset_id" bigint NOT NULL REFERENCES "assets_asset" ("id") DEFERRABLE INITIALLY DEFERRED, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "journal_entry_id" bigint NULL REFERENCES "accounting_journalentry" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "assets_asset_created_at_adc31ba0" ON "assets_asset" ("created_at");
CREATE INDEX "assets_asset_code_135ade07" ON "assets_asset" ("code");
CREATE INDEX "assets_asset_status_617037a1" ON "assets_asset" ("status");
CREATE INDEX "assets_asset_assigned_to_id_79cd9dd3" ON "assets_asset" ("assigned_to_id");
CREATE INDEX "assets_asset_company_id_681456e5" ON "assets_asset" ("company_id");
CREATE INDEX "assets_asset_created_by_id_4d70f031" ON "assets_asset" ("created_by_id");
CREATE INDEX "assets_assetassignment_created_at_86e8ce25" ON "assets_assetassignment" ("created_at");
CREATE INDEX "assets_assetassignment_asset_id_dc1a4798" ON "assets_assetassignment" ("asset_id");
CREATE INDEX "assets_assetassignment_company_id_da1ad310" ON "assets_assetassignment" ("company_id");
CREATE INDEX "assets_assetassignment_created_by_id_65dfb183" ON "assets_assetassignment" ("created_by_id");
CREATE INDEX "assets_assetassignment_employee_id_b89c8743" ON "assets_assetassignment" ("employee_id");
CREATE INDEX "assets_assetcategory_created_at_4c555ad9" ON "assets_assetcategory" ("created_at");
CREATE INDEX "assets_assetcategory_company_id_aef18c7b" ON "assets_assetcategory" ("company_id");
CREATE INDEX "assets_assetcategory_created_by_id_a8c8b244" ON "assets_assetcategory" ("created_by_id");
CREATE INDEX "assets_asset_category_id_b30c6baf" ON "assets_asset" ("category_id");
CREATE INDEX "assets_assethistory_created_at_2b99c4e7" ON "assets_assethistory" ("created_at");
CREATE INDEX "assets_assethistory_asset_id_83c6c599" ON "assets_assethistory" ("asset_id");
CREATE INDEX "assets_assethistory_company_id_46aac86c" ON "assets_assethistory" ("company_id");
CREATE INDEX "assets_assethistory_created_by_id_38c5726c" ON "assets_assethistory" ("created_by_id");
CREATE INDEX "assets_assethistory_performed_by_id_75df1076" ON "assets_assethistory" ("performed_by_id");
CREATE INDEX "assets_assetmaintenance_created_at_e53c40e3" ON "assets_assetmaintenance" ("created_at");
CREATE INDEX "assets_assetmaintenance_asset_id_5f3dbcf6" ON "assets_assetmaintenance" ("asset_id");
CREATE INDEX "assets_assetmaintenance_company_id_24e4a768" ON "assets_assetmaintenance" ("company_id");
CREATE INDEX "assets_assetmaintenance_created_by_id_eeaaeac0" ON "assets_assetmaintenance" ("created_by_id");
CREATE INDEX "assets_assetmaintenance_journal_entry_id_3c57b489" ON "assets_assetmaintenance" ("journal_entry_id");
COMMIT;
-- Migration: fleet.0001_initial
BEGIN;
--
-- Create model Driver
--
CREATE TABLE "fleet_driver" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(150) NOT NULL, "license_number" varchar(60) NOT NULL, "license_expiry" date NULL, "phone" varchar(30) NOT NULL, "email" varchar(254) NOT NULL, "is_active" bool NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "employee_id" bigint NULL REFERENCES "hr_employee" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Vehicle
--
CREATE TABLE "fleet_vehicle" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "plate_number" varchar(30) NOT NULL, "make" varchar(60) NOT NULL, "model_name" varchar(60) NOT NULL, "year" integer unsigned NULL CHECK ("year" >= 0), "vehicle_type" varchar(60) NOT NULL, "ownership" varchar(20) NOT NULL, "status" varchar(20) NOT NULL, "purchase_date" date NULL, "purchase_cost" decimal NOT NULL, "odometer" decimal NOT NULL, "insurance_expiry" date NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Trip
--
CREATE TABLE "fleet_trip" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "origin" varchar(150) NOT NULL, "destination" varchar(150) NOT NULL, "purpose" varchar(200) NOT NULL, "start_time" datetime NULL, "end_time" datetime NULL, "start_odometer" decimal NULL, "end_odometer" decimal NULL, "distance" decimal NOT NULL, "status" varchar(20) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "driver_id" bigint NOT NULL REFERENCES "fleet_driver" ("id") DEFERRABLE INITIALLY DEFERRED, "vehicle_id" bigint NOT NULL REFERENCES "fleet_vehicle" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model FuelLog
--
CREATE TABLE "fleet_fuellog" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "date" date NOT NULL, "liters" decimal NOT NULL, "unit_cost" decimal NOT NULL, "total_cost" decimal NOT NULL, "odometer" decimal NULL, "station" varchar(120) NOT NULL, "receipt" varchar(100) NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "driver_id" bigint NULL REFERENCES "fleet_driver" ("id") DEFERRABLE INITIALLY DEFERRED, "vehicle_id" bigint NOT NULL REFERENCES "fleet_vehicle" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model VehicleMaintenance
--
CREATE TABLE "fleet_vehiclemaintenance" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "maintenance_type" varchar(80) NOT NULL, "date" date NOT NULL, "cost" decimal NOT NULL, "description" text NOT NULL, "vendor" varchar(150) NOT NULL, "next_due_date" date NULL, "status" varchar(20) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "vehicle_id" bigint NOT NULL REFERENCES "fleet_vehicle" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create constraint uniq_vehicle_plate_per_company on model vehicle
--
CREATE TABLE "new__fleet_vehicle" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "plate_number" varchar(30) NOT NULL, "make" varchar(60) NOT NULL, "model_name" varchar(60) NOT NULL, "year" integer unsigned NULL CHECK ("year" >= 0), "vehicle_type" varchar(60) NOT NULL, "ownership" varchar(20) NOT NULL, "status" varchar(20) NOT NULL, "purchase_date" date NULL, "purchase_cost" decimal NOT NULL, "odometer" decimal NOT NULL, "insurance_expiry" date NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_vehicle_plate_per_company" UNIQUE ("company_id", "plate_number"));
INSERT INTO "new__fleet_vehicle" ("id", "created_at", "updated_at", "name", "plate_number", "make", "model_name", "year", "vehicle_type", "ownership", "status", "purchase_date", "purchase_cost", "odometer", "insurance_expiry", "notes", "company_id", "created_by_id") SELECT "id", "created_at", "updated_at", "name", "plate_number", "make", "model_name", "year", "vehicle_type", "ownership", "status", "purchase_date", "purchase_cost", "odometer", "insurance_expiry", "notes", "company_id", "created_by_id" FROM "fleet_vehicle";
DROP TABLE "fleet_vehicle";
ALTER TABLE "new__fleet_vehicle" RENAME TO "fleet_vehicle";
CREATE INDEX "fleet_driver_created_at_b2a73b8d" ON "fleet_driver" ("created_at");
CREATE INDEX "fleet_driver_company_id_7cd3140a" ON "fleet_driver" ("company_id");
CREATE INDEX "fleet_driver_created_by_id_635a5b46" ON "fleet_driver" ("created_by_id");
CREATE INDEX "fleet_driver_employee_id_424065f4" ON "fleet_driver" ("employee_id");
CREATE INDEX "fleet_trip_created_at_91f81702" ON "fleet_trip" ("created_at");
CREATE INDEX "fleet_trip_company_id_3781cc03" ON "fleet_trip" ("company_id");
CREATE INDEX "fleet_trip_created_by_id_980a2281" ON "fleet_trip" ("created_by_id");
CREATE INDEX "fleet_trip_driver_id_00784cc4" ON "fleet_trip" ("driver_id");
CREATE INDEX "fleet_trip_vehicle_id_dbd0de5a" ON "fleet_trip" ("vehicle_id");
CREATE INDEX "fleet_fuellog_created_at_24964e7f" ON "fleet_fuellog" ("created_at");
CREATE INDEX "fleet_fuellog_company_id_302c9070" ON "fleet_fuellog" ("company_id");
CREATE INDEX "fleet_fuellog_created_by_id_eb299847" ON "fleet_fuellog" ("created_by_id");
CREATE INDEX "fleet_fuellog_driver_id_2f64594a" ON "fleet_fuellog" ("driver_id");
CREATE INDEX "fleet_fuellog_vehicle_id_84aa6c18" ON "fleet_fuellog" ("vehicle_id");
CREATE INDEX "fleet_vehiclemaintenance_created_at_82523eff" ON "fleet_vehiclemaintenance" ("created_at");
CREATE INDEX "fleet_vehiclemaintenance_company_id_f74cc6fa" ON "fleet_vehiclemaintenance" ("company_id");
CREATE INDEX "fleet_vehiclemaintenance_created_by_id_1c72d25d" ON "fleet_vehiclemaintenance" ("created_by_id");
CREATE INDEX "fleet_vehiclemaintenance_vehicle_id_dfc8c124" ON "fleet_vehiclemaintenance" ("vehicle_id");
CREATE INDEX "fleet_vehicle_created_at_75745322" ON "fleet_vehicle" ("created_at");
CREATE INDEX "fleet_vehicle_company_id_262e7244" ON "fleet_vehicle" ("company_id");
CREATE INDEX "fleet_vehicle_created_by_id_6ffa9211" ON "fleet_vehicle" ("created_by_id");
COMMIT;
-- Migration: visitors.0001_initial
BEGIN;
--
-- Create model Visitor
--
CREATE TABLE "visitors_visitor" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "full_name" varchar(150) NOT NULL, "email" varchar(254) NOT NULL, "phone" varchar(30) NOT NULL, "company_name" varchar(150) NOT NULL, "id_number" varchar(60) NOT NULL, "photo" varchar(100) NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Visit
--
CREATE TABLE "visitors_visit" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "purpose" varchar(250) NOT NULL, "scheduled_start" datetime NOT NULL, "scheduled_end" datetime NULL, "check_in" datetime NULL, "check_out" datetime NULL, "pass_code" char(32) NOT NULL UNIQUE, "status" varchar(20) NOT NULL, "host_notified" bool NOT NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "host_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "visitor_id" bigint NOT NULL REFERENCES "visitors_visitor" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "visitors_visitor_created_at_b72e20ea" ON "visitors_visitor" ("created_at");
CREATE INDEX "visitors_visitor_company_id_9d57f41d" ON "visitors_visitor" ("company_id");
CREATE INDEX "visitors_visitor_created_by_id_6c5decd1" ON "visitors_visitor" ("created_by_id");
CREATE INDEX "visitors_visit_created_at_00507992" ON "visitors_visit" ("created_at");
CREATE INDEX "visitors_visit_status_f57aee34" ON "visitors_visit" ("status");
CREATE INDEX "visitors_visit_company_id_50805fbd" ON "visitors_visit" ("company_id");
CREATE INDEX "visitors_visit_created_by_id_b6d5cf0a" ON "visitors_visit" ("created_by_id");
CREATE INDEX "visitors_visit_host_id_fd567042" ON "visitors_visit" ("host_id");
CREATE INDEX "visitors_visit_visitor_id_c48eeb82" ON "visitors_visit" ("visitor_id");
COMMIT;
-- Migration: documents.0001_initial
BEGIN;
--
-- Create model DocumentCategory
--
CREATE TABLE "documents_documentcategory" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "description" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Document
--
CREATE TABLE "documents_document" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "title" varchar(200) NOT NULL, "description" text NOT NULL, "file" varchar(100) NOT NULL, "file_type" varchar(20) NOT NULL, "file_size" bigint unsigned NOT NULL CHECK ("file_size" >= 0), "checksum" varchar(64) NOT NULL, "version" integer unsigned NOT NULL CHECK ("version" >= 0), "visibility" varchar(20) NOT NULL, "folder" varchar(150) NOT NULL, "tags" varchar(250) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "owner_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "category_id" bigint NULL REFERENCES "documents_documentcategory" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE "documents_document_allowed_roles" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "document_id" bigint NOT NULL REFERENCES "documents_document" ("id") DEFERRABLE INITIALLY DEFERRED, "role_id" bigint NOT NULL REFERENCES "accounts_role" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model DocumentVersion
--
CREATE TABLE "documents_documentversion" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "version" integer unsigned NOT NULL CHECK ("version" >= 0), "file" varchar(100) NOT NULL, "file_size" bigint unsigned NOT NULL CHECK ("file_size" >= 0), "checksum" varchar(64) NOT NULL, "notes" varchar(250) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "document_id" bigint NOT NULL REFERENCES "documents_document" ("id") DEFERRABLE INITIALLY DEFERRED, "uploaded_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_document_version" UNIQUE ("company_id", "document_id", "version"));
CREATE INDEX "documents_documentcategory_created_at_8a8ff105" ON "documents_documentcategory" ("created_at");
CREATE INDEX "documents_documentcategory_company_id_9aea3593" ON "documents_documentcategory" ("company_id");
CREATE INDEX "documents_documentcategory_created_by_id_2953db93" ON "documents_documentcategory" ("created_by_id");
CREATE INDEX "documents_document_created_at_8fa354e8" ON "documents_document" ("created_at");
CREATE INDEX "documents_document_company_id_a2323c19" ON "documents_document" ("company_id");
CREATE INDEX "documents_document_created_by_id_7d00c649" ON "documents_document" ("created_by_id");
CREATE INDEX "documents_document_owner_id_04d2b723" ON "documents_document" ("owner_id");
CREATE INDEX "documents_document_category_id_99a4d66f" ON "documents_document" ("category_id");
CREATE UNIQUE INDEX "documents_document_allowed_roles_document_id_role_id_5dc69255_uniq" ON "documents_document_allowed_roles" ("document_id", "role_id");
CREATE INDEX "documents_document_allowed_roles_document_id_83a775b1" ON "documents_document_allowed_roles" ("document_id");
CREATE INDEX "documents_document_allowed_roles_role_id_c9994fa2" ON "documents_document_allowed_roles" ("role_id");
CREATE INDEX "documents_documentversion_created_at_739ec26e" ON "documents_documentversion" ("created_at");
CREATE INDEX "documents_documentversion_company_id_d4312be6" ON "documents_documentversion" ("company_id");
CREATE INDEX "documents_documentversion_created_by_id_aaa305f1" ON "documents_documentversion" ("created_by_id");
CREATE INDEX "documents_documentversion_document_id_42757b7a" ON "documents_documentversion" ("document_id");
CREATE INDEX "documents_documentversion_uploaded_by_id_85e31609" ON "documents_documentversion" ("uploaded_by_id");
COMMIT;
-- Migration: notifications.0001_initial
BEGIN;
--
-- Create model Notification
--
CREATE TABLE "notifications_notification" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "title" varchar(180) NOT NULL, "message" text NOT NULL, "level" varchar(10) NOT NULL, "category" varchar(60) NOT NULL, "action_url" varchar(300) NOT NULL, "is_read" bool NOT NULL, "read_at" datetime NULL, "metadata" text NOT NULL CHECK ((JSON_VALID("metadata") OR "metadata" IS NULL)), "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "recipient_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model NotificationLog
--
CREATE TABLE "notifications_notificationlog" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "channel" varchar(20) NOT NULL, "recipient" varchar(254) NOT NULL, "subject" varchar(200) NOT NULL, "message" text NOT NULL, "status" varchar(10) NOT NULL, "provider" varchar(60) NOT NULL, "error" varchar(300) NOT NULL, "metadata" text NOT NULL CHECK ((JSON_VALID("metadata") OR "metadata" IS NULL)), "sent_at" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "notification_id" bigint NULL REFERENCES "notifications_notification" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model NotificationPreference
--
CREATE TABLE "notifications_notificationpreference" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "in_app_enabled" bool NOT NULL, "email_enabled" bool NOT NULL, "sms_enabled" bool NOT NULL, "whatsapp_enabled" bool NOT NULL, "push_enabled" bool NOT NULL, "user_id" bigint NOT NULL UNIQUE REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create index notificatio_recipie_4e3567_idx on field(s) recipient, is_read of model notification
--
CREATE INDEX "notificatio_recipie_4e3567_idx" ON "notifications_notification" ("recipient_id", "is_read");
--
-- Create index notificatio_status_d69daf_idx on field(s) status, channel of model notificationlog
--
CREATE INDEX "notificatio_status_d69daf_idx" ON "notifications_notificationlog" ("status", "channel");
CREATE INDEX "notifications_notification_created_at_10160fdd" ON "notifications_notification" ("created_at");
CREATE INDEX "notifications_notification_category_abc01d3e" ON "notifications_notification" ("category");
CREATE INDEX "notifications_notification_is_read_21b215ac" ON "notifications_notification" ("is_read");
CREATE INDEX "notifications_notification_company_id_b6cbe5b5" ON "notifications_notification" ("company_id");
CREATE INDEX "notifications_notification_created_by_id_44297423" ON "notifications_notification" ("created_by_id");
CREATE INDEX "notifications_notification_recipient_id_d055f3f0" ON "notifications_notification" ("recipient_id");
CREATE INDEX "notifications_notificationlog_created_at_d5a0fcfb" ON "notifications_notificationlog" ("created_at");
CREATE INDEX "notifications_notificationlog_status_167f7719" ON "notifications_notificationlog" ("status");
CREATE INDEX "notifications_notificationlog_company_id_78b32737" ON "notifications_notificationlog" ("company_id");
CREATE INDEX "notifications_notificationlog_created_by_id_568cd8fe" ON "notifications_notificationlog" ("created_by_id");
CREATE INDEX "notifications_notificationlog_notification_id_084417a8" ON "notifications_notificationlog" ("notification_id");
COMMIT;
-- Migration: messaging.0001_initial
BEGIN;
--
-- Create model ChatRoom
--
CREATE TABLE "messaging_chatroom" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(150) NOT NULL, "room_type" varchar(10) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Message
--
CREATE TABLE "messaging_message" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "body" text NOT NULL, "attachment" varchar(100) NULL, "attachment_name" varchar(200) NOT NULL, "edited_at" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "room_id" bigint NOT NULL REFERENCES "messaging_chatroom" ("id") DEFERRABLE INITIALLY DEFERRED, "sender_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model MessageRead
--
CREATE TABLE "messaging_messageread" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "read_at" datetime NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "message_id" bigint NOT NULL REFERENCES "messaging_message" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model RoomMembership
--
CREATE TABLE "messaging_roommembership" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "role" varchar(10) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "room_id" bigint NOT NULL REFERENCES "messaging_chatroom" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Add field members to chatroom
--
CREATE TABLE "new__messaging_chatroom" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(150) NOT NULL, "room_type" varchar(10) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__messaging_chatroom" ("id", "created_at", "updated_at", "name", "room_type", "company_id", "created_by_id") SELECT "id", "created_at", "updated_at", "name", "room_type", "company_id", "created_by_id" FROM "messaging_chatroom";
DROP TABLE "messaging_chatroom";
ALTER TABLE "new__messaging_chatroom" RENAME TO "messaging_chatroom";
CREATE INDEX "messaging_message_created_at_f4945c0f" ON "messaging_message" ("created_at");
CREATE INDEX "messaging_message_company_id_353efea5" ON "messaging_message" ("company_id");
CREATE INDEX "messaging_message_created_by_id_8c40f7ec" ON "messaging_message" ("created_by_id");
CREATE INDEX "messaging_message_room_id_5cecea0c" ON "messaging_message" ("room_id");
CREATE INDEX "messaging_message_sender_id_7a7088e6" ON "messaging_message" ("sender_id");
CREATE INDEX "messaging_messageread_created_at_9a8d164b" ON "messaging_messageread" ("created_at");
CREATE INDEX "messaging_messageread_company_id_8f5fde4b" ON "messaging_messageread" ("company_id");
CREATE INDEX "messaging_messageread_created_by_id_1e7475d3" ON "messaging_messageread" ("created_by_id");
CREATE INDEX "messaging_messageread_message_id_93c0f653" ON "messaging_messageread" ("message_id");
CREATE INDEX "messaging_messageread_user_id_f6c813c8" ON "messaging_messageread" ("user_id");
CREATE INDEX "messaging_roommembership_created_at_272bf973" ON "messaging_roommembership" ("created_at");
CREATE INDEX "messaging_roommembership_company_id_ebe3def6" ON "messaging_roommembership" ("company_id");
CREATE INDEX "messaging_roommembership_created_by_id_d5f91ede" ON "messaging_roommembership" ("created_by_id");
CREATE INDEX "messaging_roommembership_room_id_2253fa2c" ON "messaging_roommembership" ("room_id");
CREATE INDEX "messaging_roommembership_user_id_83baf445" ON "messaging_roommembership" ("user_id");
CREATE INDEX "messaging_chatroom_created_at_136089db" ON "messaging_chatroom" ("created_at");
CREATE INDEX "messaging_chatroom_room_type_34680893" ON "messaging_chatroom" ("room_type");
CREATE INDEX "messaging_chatroom_company_id_ed4f3772" ON "messaging_chatroom" ("company_id");
CREATE INDEX "messaging_chatroom_created_by_id_2d30f26a" ON "messaging_chatroom" ("created_by_id");
--
-- Create index messaging_m_room_id_689271_idx on field(s) room, created_at of model message
--
CREATE INDEX "messaging_m_room_id_689271_idx" ON "messaging_message" ("room_id", "created_at");
--
-- Create constraint uniq_message_read on model messageread
--
CREATE TABLE "new__messaging_messageread" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "read_at" datetime NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "message_id" bigint NOT NULL REFERENCES "messaging_message" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_message_read" UNIQUE ("company_id", "message_id", "user_id"));
INSERT INTO "new__messaging_messageread" ("id", "created_at", "updated_at", "read_at", "company_id", "created_by_id", "message_id", "user_id") SELECT "id", "created_at", "updated_at", "read_at", "company_id", "created_by_id", "message_id", "user_id" FROM "messaging_messageread";
DROP TABLE "messaging_messageread";
ALTER TABLE "new__messaging_messageread" RENAME TO "messaging_messageread";
CREATE INDEX "messaging_messageread_created_at_9a8d164b" ON "messaging_messageread" ("created_at");
CREATE INDEX "messaging_messageread_company_id_8f5fde4b" ON "messaging_messageread" ("company_id");
CREATE INDEX "messaging_messageread_created_by_id_1e7475d3" ON "messaging_messageread" ("created_by_id");
CREATE INDEX "messaging_messageread_message_id_93c0f653" ON "messaging_messageread" ("message_id");
CREATE INDEX "messaging_messageread_user_id_f6c813c8" ON "messaging_messageread" ("user_id");
--
-- Create constraint uniq_room_member on model roommembership
--
CREATE TABLE "new__messaging_roommembership" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "role" varchar(10) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "room_id" bigint NOT NULL REFERENCES "messaging_chatroom" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "uniq_room_member" UNIQUE ("company_id", "room_id", "user_id"));
INSERT INTO "new__messaging_roommembership" ("id", "created_at", "updated_at", "role", "company_id", "created_by_id", "room_id", "user_id") SELECT "id", "created_at", "updated_at", "role", "company_id", "created_by_id", "room_id", "user_id" FROM "messaging_roommembership";
DROP TABLE "messaging_roommembership";
ALTER TABLE "new__messaging_roommembership" RENAME TO "messaging_roommembership";
CREATE INDEX "messaging_roommembership_created_at_272bf973" ON "messaging_roommembership" ("created_at");
CREATE INDEX "messaging_roommembership_company_id_ebe3def6" ON "messaging_roommembership" ("company_id");
CREATE INDEX "messaging_roommembership_created_by_id_d5f91ede" ON "messaging_roommembership" ("created_by_id");
CREATE INDEX "messaging_roommembership_room_id_2253fa2c" ON "messaging_roommembership" ("room_id");
CREATE INDEX "messaging_roommembership_user_id_83baf445" ON "messaging_roommembership" ("user_id");
COMMIT;
-- Migration: calendar.0001_initial
BEGIN;
--
-- Create model Event
--
CREATE TABLE "calendar_event" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "title" varchar(180) NOT NULL, "event_type" varchar(20) NOT NULL, "start" datetime NOT NULL, "end" datetime NULL, "all_day" bool NOT NULL, "location" varchar(200) NOT NULL, "description" text NOT NULL, "reference" varchar(100) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE "calendar_event_attendees" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "event_id" bigint NOT NULL REFERENCES "calendar_event" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "calendar_event_created_at_dcfe8ad6" ON "calendar_event" ("created_at");
CREATE INDEX "calendar_event_company_id_b75fd39b" ON "calendar_event" ("company_id");
CREATE INDEX "calendar_event_created_by_id_5d868bc5" ON "calendar_event" ("created_by_id");
CREATE UNIQUE INDEX "calendar_event_attendees_event_id_user_id_b40af6ad_uniq" ON "calendar_event_attendees" ("event_id", "user_id");
CREATE INDEX "calendar_event_attendees_event_id_60143cd7" ON "calendar_event_attendees" ("event_id");
CREATE INDEX "calendar_event_attendees_user_id_c61ff937" ON "calendar_event_attendees" ("user_id");
COMMIT;
-- Migration: reports.0001_initial
BEGIN;
--
-- Create model ReportSchedule
--
CREATE TABLE "reports_reportschedule" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(150) NOT NULL, "report_type" varchar(40) NOT NULL, "fmt" varchar(10) NOT NULL, "frequency" varchar(10) NOT NULL, "recipients" text NOT NULL, "is_active" bool NOT NULL, "last_run" datetime NULL, "next_run" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "reports_reportschedule_created_at_f11023f4" ON "reports_reportschedule" ("created_at");
CREATE INDEX "reports_reportschedule_company_id_703e06df" ON "reports_reportschedule" ("company_id");
CREATE INDEX "reports_reportschedule_created_by_id_7146245b" ON "reports_reportschedule" ("created_by_id");
COMMIT;
-- Migration: integrations.0001_initial
BEGIN;
--
-- Create model Integration
--
CREATE TABLE "integrations_integration" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "provider" varchar(80) NOT NULL, "category" varchar(30) NOT NULL, "credentials" text NOT NULL, "is_active" bool NOT NULL, "status" varchar(20) NOT NULL, "last_sync_at" datetime NULL, "notes" text NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model WebhookEndpoint
--
CREATE TABLE "integrations_webhookendpoint" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "name" varchar(120) NOT NULL, "url" varchar(200) NOT NULL, "secret" text NOT NULL, "events" varchar(300) NOT NULL, "is_active" bool NOT NULL, "last_triggered_at" datetime NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model IntegrationLog
--
CREATE TABLE "integrations_integrationlog" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "action" varchar(120) NOT NULL, "status" varchar(20) NOT NULL, "message" varchar(300) NOT NULL, "company_id" bigint NOT NULL REFERENCES "company_company" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "integration_id" bigint NULL REFERENCES "integrations_integration" ("id") DEFERRABLE INITIALLY DEFERRED, "webhook_id" bigint NULL REFERENCES "integrations_webhookendpoint" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "integrations_integration_created_at_22a2ed4d" ON "integrations_integration" ("created_at");
CREATE INDEX "integrations_integration_company_id_6795a9df" ON "integrations_integration" ("company_id");
CREATE INDEX "integrations_integration_created_by_id_e7d4d0c5" ON "integrations_integration" ("created_by_id");
CREATE INDEX "integrations_webhookendpoint_created_at_87d5e52f" ON "integrations_webhookendpoint" ("created_at");
CREATE INDEX "integrations_webhookendpoint_company_id_f07aca17" ON "integrations_webhookendpoint" ("company_id");
CREATE INDEX "integrations_webhookendpoint_created_by_id_4e3668c0" ON "integrations_webhookendpoint" ("created_by_id");
CREATE INDEX "integrations_integrationlog_created_at_23e46152" ON "integrations_integrationlog" ("created_at");
CREATE INDEX "integrations_integrationlog_company_id_93a63fa0" ON "integrations_integrationlog" ("company_id");
CREATE INDEX "integrations_integrationlog_created_by_id_4c2057c1" ON "integrations_integrationlog" ("created_by_id");
CREATE INDEX "integrations_integrationlog_integration_id_fb64ae36" ON "integrations_integrationlog" ("integration_id");
CREATE INDEX "integrations_integrationlog_webhook_id_2ed991f6" ON "integrations_integrationlog" ("webhook_id");
COMMIT;
