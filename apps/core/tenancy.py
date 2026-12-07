"""Company isolation helpers (I-01). Owner: M1.

Every tenant query goes through for_org(); every object lookup through get_for_org_or_404(),
so another company's id is a plain 404 that never reveals the object exists.
"""
from django.http import Http404

from .models import OrgScopedManager, OrgScopedModel, OrgScopedQuerySet  # noqa: F401  (re-export)


def get_for_org_or_404(model, org, **lookup):
    """Fetch one object of `model` that belongs to `org`, else raise Http404."""
    if org is None:
        raise Http404("Not found.")
    manager = model._default_manager
    qs = manager.for_org(org) if hasattr(manager, "for_org") else manager.filter(organization=org)
    try:
        return qs.get(**lookup)
    except (model.DoesNotExist, ValueError, TypeError):
        raise Http404("Not found.") from None
