"""
I-01 tenancy. STAND-IN written by M2 against the frozen contract; owner M1, whose version wins on merge.

OrgScopedModel; Model.objects.for_org(org) -> QuerySet; get_for_org_or_404(model, org, **lookup)
"""
from django.db import models
from django.http import Http404


class OrgScopedQuerySet(models.QuerySet):
    def for_org(self, org):
        return self.filter(organization=org)


class OrgScopedManager(models.Manager.from_queryset(OrgScopedQuerySet)):
    pass


class OrgScopedModel(models.Model):
    organization = models.ForeignKey("core.Organization", on_delete=models.CASCADE)

    objects = OrgScopedManager()

    class Meta:
        abstract = True


def get_for_org_or_404(model, org, **lookup):
    """Another company's object is a 404, never a 403, so ids are not revealed."""
    try:
        return model.objects.filter(organization=org).get(**lookup)
    except model.DoesNotExist as exc:
        raise Http404("Not found.") from exc
