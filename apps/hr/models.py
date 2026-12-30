"""Human resources models: people, attendance, leave, recruitment and records."""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel
from apps.core.utils import next_number


class Department(TenantModel):
    """Organisational department."""

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30, blank=True)
    manager_name = models.CharField(max_length=150, blank=True)
    description = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return self.name


class Designation(TenantModel):
    """Job title / designation."""

    name = models.CharField(max_length=120)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="designations")
    grade = models.CharField(max_length=30, blank=True)
    description = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return self.name


class Employee(TenantModel):
    """Employee master record."""

    GENDER_CHOICES = [("male", "Male"), ("female", "Female"), ("other", "Other")]
    EMPLOYMENT_TYPES = [("full_time", "Full time"), ("part_time", "Part time"), ("contract", "Contract"), ("intern", "Intern")]
    STATUS_CHOICES = [("active", "Active"), ("on_leave", "On leave"), ("terminated", "Terminated")]

    employee_number = models.CharField(max_length=30, blank=True, db_index=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    hire_date = models.DateField(default=timezone.localdate)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="employees")
    designation = models.ForeignKey(Designation, null=True, blank=True, on_delete=models.SET_NULL, related_name="employees")
    branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="employees")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="employee_profiles")
    manager_name = models.CharField(max_length=150, blank=True)
    employment_type = models.CharField(max_length=20, choices=EMPLOYMENT_TYPES, default="full_time")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    basic_salary = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    bank_name = models.CharField(max_length=120, blank=True)
    bank_account = models.CharField(max_length=60, blank=True)
    tax_id = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    emergency_contact = models.CharField(max_length=200, blank=True)
    photo = models.ImageField(upload_to="employees/", blank=True, null=True)

    class Meta(TenantModel.Meta):
        ordering = ["first_name", "last_name"]
        constraints = [models.UniqueConstraint(fields=["company", "employee_number"], name="uniq_employee_number_per_company")]

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.employee_number})"

    def save(self, *args, **kwargs):
        if not self.employee_number and self.company_id:
            self.employee_number = next_number(Employee, "employee_number", "EMP-", self.company, padding=4)
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()


class Shift(TenantModel):
    """Working shift definition."""

    name = models.CharField(max_length=80)
    start_time = models.TimeField()
    end_time = models.TimeField()
    description = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.start_time:%H:%M}-{self.end_time:%H:%M})"


class Holiday(TenantModel):
    """Company holiday."""

    name = models.CharField(max_length=120)
    date = models.DateField()
    description = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["date"]

    def __str__(self):
        return f"{self.name} ({self.date})"


class Attendance(TenantModel):
    """Daily attendance record."""

    STATUS_CHOICES = [("present", "Present"), ("absent", "Absent"), ("late", "Late"), ("half_day", "Half day"), ("on_leave", "On leave")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField(default=timezone.localdate)
    shift = models.ForeignKey(Shift, null=True, blank=True, on_delete=models.SET_NULL, related_name="attendance")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="present")
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    remarks = models.CharField(max_length=200, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-date"]
        constraints = [models.UniqueConstraint(fields=["company", "employee", "date"], name="uniq_attendance_per_employee_day")]

    def __str__(self):
        return f"{self.employee.full_name} {self.date} {self.status}"


class LeaveType(TenantModel):
    """Leave category."""

    name = models.CharField(max_length=80)
    days_per_year = models.PositiveIntegerField(default=20)
    is_paid = models.BooleanField(default=True)
    requires_approval = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return self.name


class LeaveRequest(TenantModel):
    """Employee leave request with approval workflow."""

    STATUS_CHOICES = [("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected"), ("cancelled", "Cancelled")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_requests")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="leave_requests")
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", editable=False)
    approved_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.employee.full_name} {self.start_date} to {self.end_date}"

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before start date."})

    @property
    def days(self) -> int:
        if not (self.start_date and self.end_date):
            return 0
        return (self.end_date - self.start_date).days + 1


class JobOpening(TenantModel):
    """Recruitment opening."""

    STATUS_CHOICES = [("open", "Open"), ("on_hold", "On hold"), ("closed", "Closed")]

    title = models.CharField(max_length=150)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="job_openings")
    designation = models.ForeignKey(Designation, null=True, blank=True, on_delete=models.SET_NULL, related_name="job_openings")
    description = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    openings = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open")
    posted_on = models.DateField(default=timezone.localdate)

    class Meta(TenantModel.Meta):
        ordering = ["-posted_on"]

    def __str__(self):
        return self.title


class Applicant(TenantModel):
    """Candidate for a job opening."""

    STAGE_CHOICES = [("applied", "Applied"), ("screening", "Screening"), ("interview", "Interview"), ("offered", "Offered"), ("hired", "Hired"), ("rejected", "Rejected")]

    job_opening = models.ForeignKey(JobOpening, on_delete=models.CASCADE, related_name="applicants")
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    resume = models.FileField(upload_to="recruitment/", blank=True, null=True)
    stage = models.CharField(max_length=20, choices=STAGE_CHOICES, default="applied")
    notes = models.TextField(blank=True)
    applied_at = models.DateField(default=timezone.localdate)

    class Meta(TenantModel.Meta):
        ordering = ["-applied_at"]

    def __str__(self):
        return f"{self.first_name} {self.last_name} - {self.job_opening.title}"


class PerformanceReview(TenantModel):
    """Periodic employee performance review."""

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="performance_reviews")
    reviewer_name = models.CharField(max_length=150)
    review_date = models.DateField(default=timezone.localdate)
    period = models.CharField(max_length=60, blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=1, default=Decimal("3.0"), validators=[MinValueValidator(Decimal("1")), MaxValueValidator(Decimal("5"))])
    strengths = models.TextField(blank=True)
    improvements = models.TextField(blank=True)
    goals = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-review_date"]

    def __str__(self):
        return f"{self.employee.full_name} review {self.review_date}"


class TrainingRecord(TenantModel):
    """Training attended by an employee."""

    STATUS_CHOICES = [("scheduled", "Scheduled"), ("in_progress", "In progress"), ("completed", "Completed"), ("cancelled", "Cancelled")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="trainings")
    title = models.CharField(max_length=150)
    provider = models.CharField(max_length=150, blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="scheduled")
    cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    certificate = models.FileField(upload_to="training/", blank=True, null=True)

    class Meta(TenantModel.Meta):
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.title} - {self.employee.full_name}"


class Promotion(TenantModel):
    """Promotion record."""

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="promotions")
    previous_designation = models.CharField(max_length=120, blank=True)
    new_designation = models.ForeignKey(Designation, null=True, blank=True, on_delete=models.SET_NULL, related_name="promotions")
    effective_date = models.DateField()
    new_salary = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-effective_date"]

    def __str__(self):
        return f"{self.employee.full_name} promoted {self.effective_date}"


class Transfer(TenantModel):
    """Branch transfer record."""

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="transfers")
    from_branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    to_branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    effective_date = models.DateField()
    reason = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-effective_date"]

    def __str__(self):
        return f"{self.employee.full_name} transfer {self.effective_date}"


class EmployeeDocument(TenantModel):
    """Document attached to an employee file."""

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=150)
    document_type = models.CharField(max_length=60, blank=True)
    file = models.FileField(upload_to="employee_documents/")
    expiry_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.employee.full_name})"


class EmployeeContract(TenantModel):
    """Employment contract."""

    STATUS_CHOICES = [("draft", "Draft"), ("active", "Active"), ("expired", "Expired"), ("terminated", "Terminated")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="contracts")
    contract_type = models.CharField(max_length=60, default="Permanent")
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    salary = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    terms = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    file = models.FileField(upload_to="contracts/", blank=True, null=True)

    class Meta(TenantModel.Meta):
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.employee.full_name} - {self.contract_type}"


class EmployeeLoan(TenantModel):
    """Loan issued to an employee, recovered through payroll."""

    STATUS_CHOICES = [("active", "Active"), ("closed", "Closed"), ("cancelled", "Cancelled")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="loans")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    monthly_installment = models.DecimalField(max_digits=14, decimal_places=2)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    reason = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-start_date"]

    def __str__(self):
        return f"Loan {self.employee.full_name} {self.amount}"

    def save(self, *args, **kwargs):
        if self._state.adding and not self.balance:
            self.balance = self.amount
        super().save(*args, **kwargs)


class Benefit(TenantModel):
    """Benefit granted to an employee."""

    FREQUENCY_CHOICES = [("monthly", "Monthly"), ("quarterly", "Quarterly"), ("yearly", "Yearly"), ("one_time", "One time")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="benefits")
    name = models.CharField(max_length=120)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    frequency = models.CharField(max_length=20, choices=FREQUENCY_CHOICES, default="monthly")
    description = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} - {self.employee.full_name}"


class DisciplinaryRecord(TenantModel):
    """Disciplinary incident record."""

    SEVERITY_CHOICES = [("low", "Low"), ("medium", "Medium"), ("high", "High")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="disciplinary_records")
    date = models.DateField(default=timezone.localdate)
    incident = models.TextField()
    action_taken = models.TextField(blank=True)
    issued_by = models.CharField(max_length=150, blank=True)
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES, default="low")

    class Meta(TenantModel.Meta):
        ordering = ["-date"]

    def __str__(self):
        return f"{self.employee.full_name} - {self.severity} ({self.date})"
