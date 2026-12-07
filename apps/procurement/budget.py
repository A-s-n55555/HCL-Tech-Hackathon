"""Budget check (I-30). Owner: M3. Values exclude GST; budget is committed when the PO is issued."""
from dataclasses import dataclass
from decimal import Decimal

from apps.core.money import money


@dataclass
class BudgetCheck:
    remaining_before: Decimal
    remaining_after: Decimal
    ok: bool


def remaining_budget(cost_center) -> Decimal:
    return money(cost_center.annual_budget - cost_center.spent)


def check_budget(cost_center, amount) -> BudgetCheck:
    before = remaining_budget(cost_center)
    after = money(before - money(amount))
    return BudgetCheck(remaining_before=before, remaining_after=after, ok=after >= 0)
