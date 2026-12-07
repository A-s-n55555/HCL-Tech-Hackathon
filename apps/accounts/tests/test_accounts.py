"""Registration, sign-in and role tests (scenarios 1-3). Owner: M1."""
import pytest
from django.urls import reverse

from apps.accounts.forms import RegistrationForm
from apps.accounts.services import run_gstin_check
from apps.core.models import AuditLog, Organization, User

VALID = {
    "legal_name": "Asteria Logistics Private Limited",
    "company_type": "PRIVATE_LIMITED",
    "gstin": "29PQRST6789L1Z3",
    "pan": "PQRST6789L",
    "state": "Karnataka",
    "address": "12 Residency Road, Bengaluru",
    "pin_code": "560025",
    "payment_terms_days": "30",
    "name": "Divya Nair",
    "email": "Divya.Nair@asteria-log.example",
    "mobile": "9876501234",
    "password1": "Strong@2026",
    "password2": "Strong@2026",
}


def test_gstin_pan_validation(db):
    form = RegistrationForm({**VALID, "gstin": "29PQRST6789L1Z"})  # 14 characters
    assert not form.is_valid()
    assert "15 characters" in form.errors["gstin"][0]

    form = RegistrationForm({**VALID, "pan": "PQRST6789M"})  # does not match GSTIN[2:12]
    assert not form.is_valid()
    assert "characters 3 to 12" in form.errors["pan"][0]

    form = RegistrationForm({**VALID, "password1": "password", "password2": "password"})
    assert not form.is_valid() and "password1" in form.errors


def test_register_valid(client, db):
    r = client.post(reverse("accounts:register"), VALID)
    assert r.status_code == 302
    org = Organization.objects.get(gstin="29PQRST6789L1Z3")
    assert org.status == "PENDING" and org.org_code == "ORG-00001"
    admin = User.objects.get(email="divya.nair@asteria-log.example")  # stored lower-case
    assert admin.role == "ADMIN" and admin.organization == org
    assert admin.password.startswith(("argon2", "md5"))  # hashed, never plain
    assert AuditLog.objects.filter(event="COMPANY_REGISTERED", organization=org).exists()
    # The admin of a Pending company can sign in (PH-A5)
    client.logout()
    assert client.login(username="divya.nair@asteria-log.example", password="Strong@2026")


def test_duplicate_gstin(client, demo):
    data = {**VALID, "gstin": "36ABCDE1234F1Z5", "pan": "ABCDE1234F"}  # Meridian's GSTIN
    r = client.post(reverse("accounts:register"), data)
    assert r.status_code == 200
    assert "already registered" in r.content.decode()
    assert Organization.objects.filter(gstin="36ABCDE1234F1Z5").count() == 1


def test_gstin_check_activates(client, db):
    client.post(reverse("accounts:register"), VALID)
    org = Organization.objects.get(gstin="29PQRST6789L1Z3")
    assert run_gstin_check(org) is True
    org.refresh_from_db()
    assert org.status == "ACTIVE"


def test_login_generic_error(client, demo):
    wrong_password = client.post(reverse("accounts:login"), {"username": "rohan.mehta@meridian-ind.example", "password": "nope"})
    unknown_user = client.post(reverse("accounts:login"), {"username": "nobody@meridian-ind.example", "password": "Demo@1234"})
    for r in (wrong_password, unknown_user):
        assert r.status_code == 200
        assert "The email or password is incorrect." in r.content.decode()
    assert AuditLog.objects.filter(event="LOGIN_FAILED").count() == 2
    assert "rohan.mehta@" not in str(AuditLog.objects.filter(event="LOGIN_FAILED").first().data)


def test_login_success_case_insensitive(client, demo):
    r = client.post(reverse("accounts:login"), {"username": "Rohan.Mehta@Meridian-Ind.example", "password": "Demo@1234"})
    assert r.status_code == 302


@pytest.mark.parametrize(
    "key,expected",
    [("rohan", "catalog:list"), ("suresh", "procurement:inbox"), ("vikram", "procurement:inbox"),
     ("neeraj", "invoices:list"), ("admin", "accounts:company")],
)
def test_role_home(client, demo, key, expected, monkeypatch):
    from apps.accounts.services import home_url_name

    assert home_url_name(demo.user[key]) == expected
    client.force_login(demo.user[key])
    r = client.get(reverse("accounts:home"))
    assert r.status_code == 302  # to the role page, or to Ask until that page exists


def test_buyer_403(client, demo):
    client.force_login(demo.user["rohan"])
    r = client.get(reverse("accounts:company"))
    assert r.status_code == 403
    assert "do not have access" in r.content.decode()


def test_anonymous_redirected_to_login(client, db):
    r = client.get(reverse("accounts:company"))
    assert r.status_code == 302 and "/login/" in r["Location"]


def test_admin_company_page_and_add_user(client, demo):
    client.force_login(demo.user["admin"])
    assert client.get(reverse("accounts:company")).status_code == 200
    r = client.post(reverse("accounts:company"), {
        "action": "add_user", "name": "Test Buyer", "email": "test.buyer@meridian-ind.example",
        "role": "BUYER", "approver_type": "", "cost_center": demo.cost_center["CC-PUN-IT"].pk, "password": "Strong@2026",
    })
    assert r.status_code == 302
    assert User.objects.get(email="test.buyer@meridian-ind.example").organization == demo.org["MI-00418"]


def test_admin_cannot_toggle_other_company_user(client, demo):
    client.force_login(demo.user["admin"])
    r = client.post(reverse("accounts:company"), {"action": "toggle_user", "user_id": demo.user["anand"].pk})
    assert r.status_code == 404
    demo.user["anand"].refresh_from_db()
    assert demo.user["anand"].is_active


def test_logout_requires_post(client, demo):
    client.force_login(demo.user["rohan"])
    assert client.get(reverse("accounts:logout")).status_code == 405
    assert client.post(reverse("accounts:logout")).status_code == 302
