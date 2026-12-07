"""Template context shared by every page (demo date, company status). Owner: M1."""
from . import clock


def procurehub(request):
    user = getattr(request, "user", None)
    org = getattr(user, "organization", None) if user is not None and user.is_authenticated else None
    return {
        "demo_today": clock.today(),
        "current_org": org,
        "company_pending": bool(org and org.status != "ACTIVE"),
    }
