"""Catalogue pages (owner M2): list with search and filter, item detail, cart page, add to cart."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.core.errors import DomainError
from apps.core.permissions import active_company_required, role_required

from .cart import add_quantity, get_cart_summary
from .forms import AddToCartForm
from .models import CatalogItem
from .presenters import tiers_by_item
from .pricing import search_contract_items, tiers_for
from .stock import stock_status

PAGE_SIZE = 20


@role_required("BUYER")
@active_company_required
def item_list(request):
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    items = search_contract_items(request.user.organization, query=query or None, category=category or None)
    page = Paginator(items, PAGE_SIZE).get_page(request.GET.get("page"))
    tiers = tiers_by_item(request.user.organization, list(page.object_list))
    rows = [{"item": i, "tiers": tiers.get(i.pk, []), "availability": stock_status(i)} for i in page.object_list]
    return render(request, "catalog/item_list.html", {
        "page": page, "rows": rows, "q": query, "category": category,
        "categories": CatalogItem.Category.choices,
    })


@role_required("BUYER")
@active_company_required
def item_detail(request, sku):
    item = CatalogItem.objects.filter(sku=sku, is_active=True).select_related("supplier").first()
    tiers = tiers_for(request.user.organization, item) if item else []
    if not tiers:
        raise Http404("Not found.")  # not on this company's contract: same as missing
    tier_rows = [{"tier": t, "saving": item.list_price - t.unit_price} for t in tiers]
    return render(request, "catalog/item_detail.html", {
        "item": item, "tier_rows": tier_rows, "availability": stock_status(item),
        "form": AddToCartForm(initial={"sku": item.sku, "quantity": 1}),
    })


@role_required("BUYER")
@active_company_required
def cart_page(request):
    return render(request, "catalog/cart.html", {"summary": get_cart_summary(request.user)})


@require_POST
@role_required("BUYER")
@active_company_required
def cart_add(request):
    form = AddToCartForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            messages.error(request, errors[0])
        return redirect(request.META.get("HTTP_REFERER") or "catalog:list")
    try:
        add_quantity(request.user, form.cleaned_data["sku"], form.cleaned_data["quantity"])
    except DomainError as exc:
        if exc.status == 404:
            raise Http404("Not found.") from exc
        messages.error(request, next(iter(exc.fields.values()), exc.message))
        return redirect(request.META.get("HTTP_REFERER") or "catalog:list")
    messages.success(request, f"Added {form.cleaned_data['quantity']} x {form.cleaned_data['sku']} to your cart.")
    return redirect("catalog:cart")
