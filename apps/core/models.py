"""
Core models: the tenant boundary (Organization), identity (User), budgets (CostCenter),
the append-only audit trail and document numbering. Owner: M1.

Field definitions follow section 6 of the design document.
"""
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .validators import validate_gstin, validate_pan, validate_pin_code


class OrgScopedQuerySet(models.QuerySet):
    def for_org(self, org):
        """Only rows of this organization. Passing None returns nothing (fail closed)."""
        if org is None:
            return self.none()
        return self.filter(organization=org)


class OrgScopedManager(models.Manager.from_queryset(OrgScopedQuerySet)):
    pass


class OrgScopedModel(models.Model):
    """
    Abstract base for every tenant-owned model (I-01).

    Views never call .objects.all() on tenant data; they call Model.objects.for_org(org)
    or core.tenancy.get_for_org_or_404(). Subclasses may redeclare `organization` to change
    on_delete (CostCenter uses CASCADE; business documents keep PROTECT).
    """

    organization = models.ForeignKey(
        "core.Organization", on_delete=models.PROTECT, related_name="%(app_label)s_%(class)s_set"
    )

    objects = OrgScopedManager()

    class Meta:
        abstract = True


class Organization(models.Model):
    class CompanyType(models.TextChoices):
        PRIVATE_LIMITED = "PRIVATE_LIMITED", "Private limited"
        PUBLIC_LIMITED = "PUBLIC_LIMITED", "Public limited"
        LLP = "LLP", "LLP"
        PARTNERSHIP = "PARTNERSHIP", "Partnership"
        PROPRIETORSHIP = "PROPRIETORSHIP", "Proprietorship"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending verification"
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"

    org_code = models.CharField(max_length=12, unique=True)
    legal_name = models.CharField(max_length=200)
    company_type = models.CharField(max_length=20, choices=CompanyType.choices)
    gstin = models.CharField(
        max_length=15, unique=True, validators=[validate_gstin],
        error_messages={"unique": "A company with this GSTIN is already registered."},
    )
    pan = models.CharField(max_length=10, validators=[validate_pan])
    state = models.CharField(max_length=40)
    address = models.TextField()
    pin_code = models.CharField(max_length=6, validators=[validate_pin_code], blank=True)
    payment_terms_days = models.PositiveSmallIntegerField(default=30)
    credit_limit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["legal_name"]
        constraints = [
            models.CheckConstraint(condition=Q(credit_limit__gte=0), name="org_credit_limit_gte_0"),
        ]

    def __str__(self):
        return f"{self.legal_name} ({self.org_code})"

    @property
    def is_active_company(self):
        return self.status == self.Status.ACTIVE

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.gstin and self.pan and self.gstin[2:12] != self.pan:
            raise ValidationError({"pan": "PAN must match characters 3 to 12 of the GSTIN."})


class UserManager(BaseUserManager.from_queryset(OrgScopedQuerySet)):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("role", User.Role.ADMIN)
        extra.setdefault("name", "Platform admin")
        return self._create_user(email, password, **extra)

    def get_by_natural_key(self, username):
        return self.get(**{self.model.USERNAME_FIELD: (username or "").lower()})


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user: email login, one company per user (PH-A4)."""

    class Role(models.TextChoices):
        BUYER = "BUYER", "Buyer"
        APPROVER = "APPROVER", "Approver"
        FINANCE = "FINANCE", "Finance"
        MANAGER = "MANAGER", "Procurement manager"
        ADMIN = "ADMIN", "Company admin"

    class ApproverType(models.TextChoices):
        DEPT_HEAD = "DEPT_HEAD", "Department head"
        FIN_CONTROLLER = "FIN_CONTROLLER", "Finance controller"
        CFO = "CFO", "CFO"
        PROC_MANAGER = "PROC_MANAGER", "Procurement manager"

    email = models.EmailField(unique=True)
    name = models.CharField(max_length=120)
    designation = models.CharField(max_length=100, blank=True, help_text="Job title shown on the profile, e.g. Head of IT")
    mobile = models.CharField(max_length=15, blank=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, null=True, blank=True, related_name="users"
    )
    cost_center = models.ForeignKey(
        "core.CostCenter", on_delete=models.SET_NULL, null=True, blank=True, related_name="default_users"
    )
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.BUYER)
    approver_type = models.CharField(max_length=16, choices=ApproverType.choices, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(role="APPROVER") | ~Q(approver_type=""),
                name="user_approver_type_required_for_approver",
            ),
            models.CheckConstraint(
                condition=Q(organization__isnull=False) | Q(is_superuser=True),
                name="user_org_required_unless_superuser",
            ),
        ]

    def __str__(self):
        return f"{self.name} <{self.email}>"

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def get_full_name(self):
        return self.name

    def get_short_name(self):
        return self.name.split(" ")[0] if self.name else self.email

    def has_role(self, *roles):
        return self.role in roles

    @property
    def display_designation(self):
        """Job title if set, else the approver type, else the role name."""
        if self.designation:
            return self.designation
        if self.approver_type:
            return self.get_approver_type_display()
        return self.get_role_display() if self.role else ""

    @property
    def initials(self):
        parts = [p for p in (self.name or self.email).split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or "?"


class CostCenter(OrgScopedModel):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="cost_centers")
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=100)
    annual_budget = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    # Increased only when a PO is issued (orders.services.issue_po)
    spent = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    head = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="headed_cost_centers"
    )

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "code"], name="uniq_costcenter_org_code"),
            models.CheckConstraint(condition=Q(annual_budget__gte=0), name="cc_budget_gte_0"),
            models.CheckConstraint(condition=Q(spent__gte=0), name="cc_spent_gte_0"),
        ]

    def __str__(self):
        return f"{self.code} {self.name}"

    @property
    def remaining(self):
        return self.annual_budget - self.spent


class AuditLog(models.Model):
    """Append-only audit trail. No update or delete path in code; read-only in admin."""

    organization = models.ForeignKey(
        Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_entries"
    )
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    event = models.CharField(max_length=40, db_index=True)
    object_type = models.CharField(max_length=40, blank=True)
    object_id = models.CharField(max_length=40, blank=True)
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.event} {self.object_type}:{self.object_id}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise RuntimeError("AuditLog entries are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("AuditLog entries are append-only")


class DocumentSequence(models.Model):
    """Gap-free document numbers (REQ-2026, PO-MI-26, GRN-26, ORG). Used via core.numbering."""

    key = models.CharField(max_length=30, primary_key=True)
    last_value = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.key}={self.last_value}"
