"""Core seed: companies, cost centers, demo users and document sequences. Owner: M1.

All data is synthetic (Appendix A of the design document). Password for every demo user: Demo@1234.
Keys put on ctx for later seeds: ctx.org['MI-00418'], ctx.user['rohan'], ctx.cost_center['CC-PUN-IT'].
"""
from decimal import Decimal

from .models import CostCenter, DocumentSequence, Organization, User

DEMO_PASSWORD = "Demo@1234"

ORGANIZATIONS = [
    {
        "org_code": "MI-00418",
        "legal_name": "Meridian Industries Private Limited",
        "company_type": Organization.CompanyType.PRIVATE_LIMITED,
        "gstin": "36ABCDE1234F1Z5",
        "pan": "ABCDE1234F",
        "state": "Telangana",
        "address": "Plot 14, HITEC City Road, Madhapur, Hyderabad",
        "pin_code": "500081",
        "payment_terms_days": 30,
        "credit_limit": Decimal("5000000.00"),
        "status": Organization.Status.ACTIVE,
    },
    {
        "org_code": "ZT-00207",
        "legal_name": "Zenith Textiles Private Limited",
        "company_type": Organization.CompanyType.PRIVATE_LIMITED,
        "gstin": "24FGHIJ5678K1Z2",
        "pan": "FGHIJ5678K",
        "state": "Gujarat",
        "address": "Unit 7, Ring Road Textile Market, Surat",
        "pin_code": "395002",
        "payment_terms_days": 45,
        "credit_limit": Decimal("3000000.00"),
        "status": Organization.Status.ACTIVE,
    },
]

COST_CENTERS = [
    # org, code, name, annual budget, spent
    ("MI-00418", "CC-PUN-IT", "Pune Delivery Center IT", Decimal("5000000.00"), Decimal("3150000.00")),
    ("MI-00418", "CC-HYD-OPS", "Hyderabad Office Operations", Decimal("4000000.00"), Decimal("1506000.00")),
    ("ZT-00207", "CC-SUR-ADM", "Surat Head Office Administration", Decimal("2500000.00"), Decimal("400000.00")),
]

USERS = [
    # key, email, name, role, approver_type, org, default cost center, designation
    ("rohan", "rohan.mehta@meridian-ind.example", "Rohan Mehta", "BUYER", "", "MI-00418", "CC-PUN-IT",
     "IT Procurement Executive, Pune"),
    ("meera", "meera.pillai@meridian-ind.example", "Meera Pillai", "BUYER", "", "MI-00418", "CC-HYD-OPS",
     "Operations Executive, Hyderabad"),
    ("suresh", "suresh.menon@meridian-ind.example", "Suresh Menon", "APPROVER", "DEPT_HEAD", "MI-00418", None,
     "Head of IT and Operations"),
    ("kavita", "kavita.rao@meridian-ind.example", "Kavita Rao", "APPROVER", "FIN_CONTROLLER", "MI-00418", None,
     "Financial Controller"),
    ("neeraj", "neeraj.bhat@meridian-ind.example", "Neeraj Bhat", "FINANCE", "", "MI-00418", None,
     "Accounts Payable Officer"),
    ("vikram", "vikram.shah@meridian-ind.example", "Vikram Shah", "MANAGER", "PROC_MANAGER", "MI-00418", None,
     "Head of Procurement"),
    ("lakshmi", "lakshmi.iyer@meridian-ind.example", "Lakshmi Iyer", "APPROVER", "CFO", "MI-00418", None,
     "Chief Financial Officer"),
    ("admin", "admin@meridian-ind.example", "Meridian Admin", "ADMIN", "", "MI-00418", None,
     "Company Administrator"),
    ("anand", "anand.kulkarni@zenith-tex.example", "Anand Kulkarni", "BUYER", "", "ZT-00207", "CC-SUR-ADM",
     "Administration Buyer, Surat"),
]

# Synthetic mobile numbers shown on the profile page
MOBILES = {
    "rohan": "9876500101", "meera": "9876500102", "suresh": "9876500103", "kavita": "9876500104",
    "neeraj": "9876500105", "vikram": "9876500106", "lakshmi": "9876500107", "admin": "9876500108",
    "anand": "9876500109",
}

# Cost center heads (Department-head approvers)
HEADS = {"CC-PUN-IT": "suresh", "CC-HYD-OPS": "suresh"}

# Next numbers: REQ-2026-0457, PO-MI-26-00795, GRN-26-0220
SEQUENCES = {"REQ-2026": 456, "PO-MI-26": 794, "GRN-26": 219, "ORG": 0}


def seed(ctx):
    for data in ORGANIZATIONS:
        ctx.org[data["org_code"]] = Organization.objects.create(**data)

    for org_code, code, name, budget, spent in COST_CENTERS:
        ctx.cost_center[code] = CostCenter.objects.create(
            organization=ctx.org[org_code], code=code, name=name, annual_budget=budget, spent=spent
        )

    for key, email, name, role, approver_type, org_code, cc_code, designation in USERS:
        ctx.user[key] = User.objects.create_user(
            email=email,
            password=DEMO_PASSWORD,
            name=name,
            designation=designation,
            mobile=MOBILES.get(key, ""),
            role=role,
            approver_type=approver_type,
            organization=ctx.org[org_code],
            cost_center=ctx.cost_center.get(cc_code) if cc_code else None,
        )

    for cc_code, user_key in HEADS.items():
        cc = ctx.cost_center[cc_code]
        cc.head = ctx.user[user_key]
        cc.save(update_fields=["head"])

    for key, value in SEQUENCES.items():
        DocumentSequence.objects.update_or_create(key=key, defaults={"last_value": value})

    ctx.log(f"core: {len(ctx.org)} companies, {len(ctx.cost_center)} cost centers, {len(ctx.user)} users")
