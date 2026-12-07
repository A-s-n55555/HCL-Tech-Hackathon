"""
Identity and tenancy models. STAND-IN written by M2 (owner M1): only the fields M2's apps read
(section 5.3 of the Team guide). M1's models replace this file on merge.
"""
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models

from .tenancy import OrgScopedManager


class Organization(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        ACTIVE = "ACTIVE"
        SUSPENDED = "SUSPENDED"

    org_code = models.CharField(max_length=12, unique=True)
    legal_name = models.CharField(max_length=200)
    gstin = models.CharField(max_length=15, unique=True)
    payment_terms_days = models.PositiveSmallIntegerField(default=30)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)

    def __str__(self):
        return f"{self.legal_name} ({self.org_code})"


class CostCenter(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=100)
    annual_budget = models.DecimalField(max_digits=14, decimal_places=2)
    spent = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    head = models.ForeignKey("core.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    objects = OrgScopedManager()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_cc_code_per_org")]

    def __str__(self):
        return self.code


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("role", User.Role.ADMIN)
        return self.create_user(email, password, **extra)


class User(AbstractUser):
    class Role(models.TextChoices):
        BUYER = "BUYER"
        APPROVER = "APPROVER"
        FINANCE = "FINANCE"
        MANAGER = "MANAGER"
        ADMIN = "ADMIN"

    username = None
    first_name = None
    last_name = None
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=120)
    organization = models.ForeignKey(Organization, null=True, blank=True, on_delete=models.PROTECT)
    cost_center = models.ForeignKey(CostCenter, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.BUYER)
    approver_type = models.CharField(max_length=16, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]
    objects = UserManager()

    def __str__(self):
        return self.email
