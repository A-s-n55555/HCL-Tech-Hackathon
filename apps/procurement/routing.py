"""Approval route from the ApprovalRule rows (PH-D2, PH-D4). Owner: M3."""
from dataclasses import dataclass, field

from django.db.models import Q

from apps.core.errors import DomainError
from apps.core.models import User

from .models import ApprovalRule

APPROVER_LABEL = dict(User.ApproverType.choices)


@dataclass
class Route:
    rule_version: str
    auto_approve: bool
    steps: list = field(default_factory=list)  # approver types in order

    @property
    def labels(self):
        return [APPROVER_LABEL.get(s, s) for s in self.steps]


def _rules(org):
    own = ApprovalRule.objects.filter(organization=org, is_active=True)
    return own if own.exists() else ApprovalRule.objects.filter(organization__isnull=True, is_active=True)


def compute_route(org, value, has_off_contract: bool = False) -> Route:
    rules = _rules(org)
    band = (rules.filter(off_contract_addon=False, min_value__lte=value)
            .filter(Q(max_value__isnull=True) | Q(max_value__gte=value)).order_by("-min_value").first())
    if band is None:
        raise DomainError("NO_RULE", "No approval rule covers this value. Ask your admin to check the matrix.")
    steps = list(band.approver_sequence)
    if has_off_contract:
        addon = rules.filter(off_contract_addon=True).first()
        if addon:
            steps += [s for s in addon.approver_sequence if s not in steps]
    return Route(rule_version=band.version, auto_approve=band.auto_approve and not has_off_contract and not steps,
                 steps=steps)


def resolve_approver(org, approver_type: str, cost_center, requester):
    """Who approves a step. The Department head comes from the cost center; never the requester."""
    candidates = []
    if approver_type == "DEPT_HEAD" and cost_center.head_id:
        candidates.append(cost_center.head)
    candidates += list(User.objects.filter(organization=org, approver_type=approver_type, is_active=True)
                       .order_by("id"))
    for c in candidates:
        if c.pk != requester.pk and c.is_active:
            return c
    raise DomainError("NO_APPROVER", f"No {APPROVER_LABEL.get(approver_type, approver_type)} is set up for "
                                     "your company. Ask your admin.")


def preview(org, value, has_off_contract, cost_center, requester):
    """Route with resolved approver names, for the requisition page before submission (PH-C4)."""
    route = compute_route(org, value, has_off_contract)
    people = []
    for t in route.steps:
        try:
            people.append((APPROVER_LABEL.get(t, t), resolve_approver(org, t, cost_center, requester)))
        except DomainError:
            people.append((APPROVER_LABEL.get(t, t), None))
    return route, people
