"""Account services: company registration and the simulated GSTIN check. Owner: M1."""
from django.db import IntegrityError, transaction

from apps.core.audit import audit
from apps.core.errors import DomainError
from apps.core.models import Organization, User
from apps.core.numbering import next_number
from apps.core.validators import GSTIN_RE


def register_company(form_data) -> tuple[Organization, User]:
    """Create a PENDING company and its first user (the company Admin). PH-A1, PH-A2, PH-A5."""
    gstin = form_data["gstin"].strip().upper()
    pan = form_data["pan"].strip().upper()
    if gstin[2:12] != pan:
        raise DomainError("VALIDATION_ERROR", "PAN must match characters 3 to 12 of the GSTIN.", fields={"pan": "PAN mismatch"})
    try:
        with transaction.atomic():
            if Organization.objects.select_for_update().filter(gstin=gstin).exists():
                raise IntegrityError("duplicate gstin")
            org = Organization.objects.create(
                org_code=next_number("ORG", "ORG-{n:05d}"),
                legal_name=form_data["legal_name"].strip(),
                company_type=form_data["company_type"],
                gstin=gstin,
                pan=pan,
                state=form_data["state"],
                address=form_data["address"].strip(),
                pin_code=form_data.get("pin_code", ""),
                payment_terms_days=int(form_data.get("payment_terms_days") or 30),
                status=Organization.Status.PENDING,
            )
            user = User.objects.create_user(
                email=form_data["email"],
                password=form_data["password1"],
                name=form_data["name"].strip(),
                mobile=form_data.get("mobile", ""),
                organization=org,
                role=User.Role.ADMIN,
            )
            audit(user, org, "COMPANY_REGISTERED", org, {"gstin": gstin, "status": org.status})
    except IntegrityError:
        raise DomainError(
            "DUPLICATE_GSTIN", "A company with this GSTIN is already registered.",
            fields={"gstin": "A company with this GSTIN is already registered."},
        ) from None
    return org, user


def run_gstin_check(org, actor=None) -> bool:
    """Simulated GSTIN verification (PH-A5). Passes when the format, state code and PAN all agree.

    No external service is called: tax and identity checks are simulated in this exercise.
    """
    gstin = org.gstin or ""
    ok = bool(GSTIN_RE.match(gstin)) and 1 <= int(gstin[:2] or 0) <= 38 and gstin[2:12] == org.pan
    old = org.status
    if ok and org.status == Organization.Status.PENDING:
        org.status = Organization.Status.ACTIVE
        org.save(update_fields=["status"])
    audit(actor, org, "GSTIN_CHECK", org, {"result": "PASSED" if ok else "FAILED", "old": old, "new": org.status})
    return ok


def home_url_name(user) -> str:
    """The URL name each role lands on after sign-in (PH-A3)."""
    return {
        User.Role.BUYER: "catalog:list",
        User.Role.APPROVER: "procurement:inbox",
        User.Role.MANAGER: "procurement:inbox",
        User.Role.FINANCE: "invoices:list",
        User.Role.ADMIN: "accounts:company",
    }.get(getattr(user, "role", None), "knowledge:ask")
