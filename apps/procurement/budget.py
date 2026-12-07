"""
I-30 budget. STAND-IN written by M2 against the frozen contract; owner M3, whose version wins on merge.
The Phase 0 formula below is already the final one (Team guide, section 5.8).

remaining_budget(cost_center) -> Decimal; check_budget(cost_center, amount) -> BudgetCheck. Values exclude GST.
"""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class BudgetCheck:
    remaining_before: Decimal
    remaining_after: Decimal
    ok: bool


def remaining_budget(cost_center):
    return cost_center.annual_budget - cost_center.spent


def check_budget(cost_center, amount):
    before = remaining_budget(cost_center)
    after = before - Decimal(amount)
    return BudgetCheck(before, after, after >= 0)
