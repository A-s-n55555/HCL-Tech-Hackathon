"""
Core demo data (synthetic). STAND-IN written by M2 so the catalogue and assistant can be demoed;
owner M1, whose seed (9 users, sequences) wins on merge.
"""
from decimal import Decimal

from .models import CostCenter, Organization, User

PASSWORD = "Demo@1234"


def seed(ctx):
    meridian = Organization.objects.create(
        org_code="MI-00418", legal_name="Meridian Industries Private Limited",
        gstin="36ABCDE1234F1Z5", payment_terms_days=30, status=Organization.Status.ACTIVE)
    zenith = Organization.objects.create(
        org_code="ZT-00207", legal_name="Zenith Textiles", gstin="27ZYXWV9876K1Z2",
        payment_terms_days=45, status=Organization.Status.ACTIVE)
    pun = CostCenter.objects.create(organization=meridian, code="CC-PUN-IT", name="Pune Delivery Center IT",
                                    annual_budget=Decimal("5000000"), spent=Decimal("3150000"))
    hyd = CostCenter.objects.create(organization=meridian, code="CC-HYD-OPS", name="Hyderabad Operations",
                                    annual_budget=Decimal("3000000"), spent=Decimal("1200000"))
    znt = CostCenter.objects.create(organization=zenith, code="CC-SUR-IT", name="Surat IT",
                                    annual_budget=Decimal("2000000"), spent=Decimal("500000"))
    users = {
        "rohan": User.objects.create_user("rohan.mehta@meridian-ind.example", PASSWORD, name="Rohan Mehta",
                                          organization=meridian, cost_center=pun, role=User.Role.BUYER),
        "meera": User.objects.create_user("meera.pillai@meridian-ind.example", PASSWORD, name="Meera Pillai",
                                          organization=meridian, cost_center=hyd, role=User.Role.BUYER),
        "anand": User.objects.create_user("anand.kulkarni@zenith-tex.example", PASSWORD, name="Anand Kulkarni",
                                          organization=zenith, cost_center=znt, role=User.Role.BUYER),
        "neeraj": User.objects.create_user("neeraj.bhat@meridian-ind.example", PASSWORD, name="Neeraj Bhat",
                                           organization=meridian, role=User.Role.FINANCE),
    }
    ctx.update(orgs={"MI-00418": meridian, "ZT-00207": zenith},
               cost_centers={"CC-PUN-IT": pun, "CC-HYD-OPS": hyd, "CC-SUR-IT": znt}, users=users)
    return ctx
