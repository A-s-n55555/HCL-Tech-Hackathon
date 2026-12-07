"""Profile menu and My profile page for every role. Owner: M1."""
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts.services import approval_authority
from apps.core.models import User
from apps.procurement.models import ApprovalRule

from .test_accounts import VALID


@pytest.fixture
def matrix(db):
    """The 2026.2 platform approval matrix (same bands as the procurement seed)."""
    bands = [
        ("0", "50000", [], True),
        ("50000.01", "500000", ["DEPT_HEAD"], False),
        ("500000.01", "2500000", ["DEPT_HEAD", "FIN_CONTROLLER"], False),
        ("2500000.01", None, ["DEPT_HEAD", "FIN_CONTROLLER", "CFO"], False),
    ]
    for lo, hi, seq, auto in bands:
        ApprovalRule.objects.create(version="2026.2", min_value=Decimal(lo), max_value=Decimal(hi) if hi else None,
                                    approver_sequence=seq, auto_approve=auto)
    ApprovalRule.objects.create(version="2026.2", min_value=Decimal("0"), approver_sequence=["PROC_MANAGER"],
                                off_contract_addon=True)


@pytest.mark.parametrize("key, designation, role_label", [
    ("rohan", "IT Procurement Executive, Pune", "Buyer"),
    ("suresh", "Head of IT and Operations", "Approver"),
    ("kavita", "Financial Controller", "Approver"),
    ("lakshmi", "Chief Financial Officer", "Approver"),
    ("neeraj", "Accounts Payable Officer", "Finance"),
    ("vikram", "Head of Procurement", "Procurement manager"),
    ("admin", "Company Administrator", "Company admin"),
    ("anand", "Administration Buyer, Surat", "Buyer"),
])
def test_every_role_sees_profile_page_and_menu(demo, login_as, key, designation, role_label):
    user = demo.user[key]
    assert user.designation == designation
    html = login_as(user).get(reverse("accounts:profile")).content.decode()
    assert user.name in html and designation in html and role_label in html
    assert user.organization.legal_name in html and user.organization.org_code in html
    assert reverse("accounts:profile") in html  # navbar menu links to the page
    assert user.initials in html and user.mobile in html


def test_profile_requires_login(db, client):
    response = client.get(reverse("accounts:profile"))
    assert response.status_code == 302 and reverse("accounts:login") in response["Location"]


def test_buyer_profile_shows_default_cost_center_budget(demo, login_as):
    html = login_as(demo.user["rohan"]).get(reverse("accounts:profile")).content.decode()
    assert "CC-PUN-IT" in html and "Default" in html
    assert "18,50,000" in html  # 50,00,000 budget - 31,50,000 spent
    assert "Approval authority" not in html


def test_department_head_profile_lists_headed_cost_centers_and_authority(demo, matrix, login_as):
    html = login_as(demo.user["suresh"]).get(reverse("accounts:profile")).content.decode()
    assert "CC-PUN-IT" in html and "CC-HYD-OPS" in html and "Head" in html
    assert "Approval authority" in html and "1 of 3" in html
    assert "Over 50,000 up to 5,00,000" in html and "Over 25,00,000" in html


def test_approval_authority_reads_the_matrix(demo, matrix):
    kavita = approval_authority(demo.user["kavita"])
    assert [(b["step"], b["steps"]) for b in kavita] == [(2, 2), (2, 3)]
    assert kavita[0]["chain"] == ["Department head", "Finance controller"]
    cfo = approval_authority(demo.user["lakshmi"])
    assert len(cfo) == 1 and cfo[0]["max_value"] is None and cfo[0]["step"] == 3
    vikram = approval_authority(demo.user["vikram"])
    assert len(vikram) == 1 and vikram[0]["off_contract"]
    assert approval_authority(demo.user["rohan"]) == []


def test_company_rules_override_platform_matrix(demo, matrix):
    ApprovalRule.objects.create(organization=demo.org["MI-00418"], version="MI-1", min_value=Decimal("0"),
                                approver_sequence=["CFO"])
    bands = approval_authority(demo.user["lakshmi"])
    assert [b["version"] for b in bands] == ["MI-1"]
    assert approval_authority(demo.user["suresh"]) == []


def test_display_designation_falls_back_to_approver_type_then_role(demo):
    user = demo.user["suresh"]
    user.designation = ""
    assert user.display_designation == "Department head"
    buyer = demo.user["rohan"]
    buyer.designation = ""
    assert buyer.display_designation == "Buyer"


def test_registration_stores_designation(db, client):
    response = client.post(
        reverse("accounts:register"), {**VALID, "designation": "Director, Operations"})
    assert response.status_code == 302
    assert User.objects.get(email="divya.nair@asteria-log.example").designation == "Director, Operations"


def test_admin_adds_user_with_designation(demo, login_as):
    client = login_as(demo.user["admin"])
    response = client.post(reverse("accounts:company"), {
        "action": "add_user", "name": "Priya Das", "email": "priya.das@meridian-ind.example",
        "designation": "Plant Head, Pune", "mobile": "9876512345", "role": "APPROVER",
        "approver_type": "DEPT_HEAD", "password": "Strong@2026",
    })
    assert response.status_code == 302
    priya = User.objects.get(email="priya.das@meridian-ind.example")
    assert priya.designation == "Plant Head, Pune" and priya.mobile == "9876512345"
    assert "Plant Head, Pune" in client.get(reverse("accounts:company")).content.decode()
