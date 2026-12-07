"""Invoice pages (Finance). Owner: M3."""
import datetime as dt
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from apps.core import clock
from apps.core.errors import DomainError
from apps.core.permissions import role_required
from apps.core.tenancy import get_for_org_or_404
from apps.orders.models import PurchaseOrder

from .matching import apply_match, three_way_match
from .models import Invoice
from .services import record_invoice, release_invoice, resolve_invoice, summary_tiles


@role_required("FINANCE")
def invoice_list(request):
    org = request.user.organization
    qs = Invoice.objects.for_org(org).select_related("po", "supplier")
    for inv in qs.exclude(status=Invoice.Status.RELEASED):
        apply_match(inv)  # the match always reflects the latest goods receipts
    status = request.GET.get("status", "")
    if status == "open":
        qs = qs.exclude(status=Invoice.Status.RELEASED)
    elif status:
        qs = qs.filter(status=status)
    return render(request, "invoices/invoice_list.html", {
        "invoices": qs, "tiles": summary_tiles(org), "status": status, "statuses": Invoice.Status.choices})


@role_required("FINANCE")
def invoice_detail(request, pk):
    inv = get_for_org_or_404(Invoice,
                             request.user.organization, pk=pk)
    result = three_way_match(inv)
    return render(request, "invoices/invoice_detail.html", {
        "inv": inv, "result": result, "resolutions": Invoice.Resolution.choices})


@role_required("FINANCE")
@require_POST
def release_view(request, pk):
    inv = get_for_org_or_404(Invoice, request.user.organization, pk=pk)
    try:
        release_invoice(inv, request.user)
    except DomainError as e:
        if e.status == 409:
            return render(request, "403.html", {"message": e.message, "title": "Cannot release"}, status=409)
        messages.error(request, e.message)
    else:
        messages.success(request, "Released for payment (sandbox).")
    return redirect("invoices:detail", pk=pk)


@role_required("FINANCE")
@require_POST
def resolve_view(request, pk):
    inv = get_for_org_or_404(Invoice, request.user.organization, pk=pk)
    try:
        inv = resolve_invoice(inv, request.user, request.POST.get("resolution", ""), request.POST.get("note", ""))
    except DomainError as e:
        messages.error(request, e.message)
    else:
        messages.success(request, f"Resolution recorded. Status: {inv.get_status_display()}.")
    return redirect("invoices:detail", pk=pk)


@role_required("FINANCE")
@require_http_methods(["GET", "POST"])
def invoice_create(request):
    org = request.user.organization
    pos = PurchaseOrder.objects.for_org(org).exclude(status__in=["CANCELLED", "CLOSED"])
    po = None
    if request.GET.get("po") or request.POST.get("po"):
        po = get_for_org_or_404(PurchaseOrder, org, pk=request.GET.get("po") or request.POST.get("po"))
    if request.method == "POST" and po:
        try:
            lines = []
            for pl in po.lines.all():
                q = int(request.POST.get(f"line-{pl.pk}-qty") or 0)
                p = Decimal(request.POST.get(f"line-{pl.pk}-price") or pl.unit_price)
                lines.append((pl, q, p))
            inv_date = dt.date.fromisoformat(request.POST.get("invoice_date") or clock.today().isoformat())
            inv = record_invoice(request.user, po, request.POST.get("invoice_no", "").strip(), inv_date, lines)
        except (ValueError, InvalidOperation):
            messages.error(request, "Check the quantities, prices and date.")
        except DomainError as e:
            messages.error(request, e.message)
        else:
            messages.success(request, f"{inv.invoice_no} recorded: {inv.get_status_display()}.")
            return redirect("invoices:detail", pk=inv.pk)
    return render(request, "invoices/invoice_form.html", {"pos": pos, "po": po, "today": clock.today()})
