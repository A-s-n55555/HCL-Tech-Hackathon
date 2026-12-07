"""
Catalogue JSON API (owner M2), called by fetch() from the pages; session auth and CSRF as for pages.
Shapes follow section 7.5 of the design document; errors follow section 5.5 of the Team guide.
"""
import json

from django.core.paginator import Paginator
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from apps.core.errors import DomainError
from apps.core.money import money, to_json_amount
from apps.core.permissions import active_company_required, api_error, role_required

from .cart import QTY_MESSAGE, get_cart_summary, set_quantity, summary_to_json
from .models import CatalogItem
from .presenters import item_json, tiers_by_item
from .pricing import NotOnContract, get_tier_price, search_contract_items, tiers_for
from .stock import stock_status
from .views import PAGE_SIZE


def _domain_error(exc):
    return api_error(exc.code, exc.message, exc.status, exc.fields)


@require_GET
@role_required("BUYER")
@active_company_required
def items(request):
    org = request.user.organization
    qs = search_contract_items(org, query=request.GET.get("q") or None, category=request.GET.get("category") or None)
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    tiers = tiers_by_item(org, list(page.object_list))
    return JsonResponse({
        "count": page.paginator.count, "page": page.number, "pageSize": PAGE_SIZE,
        "results": [item_json(i, tiers.get(i.pk, [])) for i in page.object_list],
    })


@require_GET
@role_required("BUYER")
@active_company_required
def price(request, sku):
    raw = request.GET.get("qty", "")
    if not raw.isdigit() or not 1 <= int(raw) <= 10000:
        return api_error("VALIDATION_ERROR", "Check the quantity.", 422, {"qty": QTY_MESSAGE})
    qty = int(raw)
    item = CatalogItem.objects.filter(sku=sku, is_active=True).first()
    try:
        if item is None:
            raise NotOnContract(sku)
        unit = get_tier_price(request.user.organization, item, qty)
    except NotOnContract:
        return api_error("NOT_FOUND", "Not found.", 404)
    tier = next(t for t in reversed(tiers_for(request.user.organization, item))
                if t.min_qty <= qty and (t.max_qty is None or qty <= t.max_qty))
    line_total = money(unit * qty)
    return JsonResponse({
        "sku": item.sku, "qty": qty, "unitPrice": to_json_amount(unit),
        "tier": {"minQty": tier.min_qty, "maxQty": tier.max_qty},
        "lineTotal": to_json_amount(line_total), "listUnitPrice": to_json_amount(item.list_price),
        "savings": to_json_amount(money(item.list_price * qty) - line_total),
        "availability": stock_status(item),
    })


@require_GET
@role_required("BUYER")
@active_company_required
def cart(request):
    return JsonResponse(summary_to_json(get_cart_summary(request.user)))


@require_POST
@role_required("BUYER")
@active_company_required
def cart_set(request):
    try:
        body = json.loads(request.body or b"")
    except ValueError:
        return api_error("BAD_REQUEST", "Request body must be JSON.", 400)
    if not isinstance(body, dict) or "sku" not in body or "quantity" not in body:
        return api_error("BAD_REQUEST", "Send sku and quantity.", 400)
    try:
        summary = set_quantity(request.user, str(body["sku"]), body["quantity"])
    except DomainError as exc:
        return _domain_error(exc)
    return JsonResponse(summary_to_json(summary))
