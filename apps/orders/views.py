"""Purchase order pages. Owner: M3."""
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from apps.core.errors import DomainError
from apps.core.permissions import active_company_required, role_required
from apps.core.tenancy import get_for_org_or_404

from .models import PurchaseOrder
from .services import line_progress, record_receipt


@role_required("BUYER", "FINANCE")
def po_list(request):
    pos = PurchaseOrder.objects.for_org(request.user.organization).select_related("requisition", "supplier")
    status = request.GET.get("status")
    if status:
        pos = pos.filter(status=status)
    return render(request, "orders/po_list.html", {"pos": pos, "status": status,
                                                   "statuses": PurchaseOrder.Status.choices})


@role_required("BUYER", "FINANCE")
def po_detail(request, pk):
    po = get_for_org_or_404(PurchaseOrder,
                            request.user.organization, pk=pk)
    return render(request, "orders/po_detail.html", {
        "po": po, "rows": line_progress(po), "receipts": po.receipts.prefetch_related("lines__po_line__item"),
        "invoices": po.invoices.all() if hasattr(po, "invoices") else []})


@role_required("BUYER")
@active_company_required
@require_http_methods(["GET", "POST"])
def record_receipt_view(request, pk):
    po = get_for_org_or_404(PurchaseOrder, request.user.organization, pk=pk)
    rows = line_progress(po)
    errors = {}
    if request.method == "POST":
        quantities = {}
        for r in rows:
            lid = r["line"].pk
            quantities[lid] = (request.POST.get(f"line-{lid}-received") or 0,
                               request.POST.get(f"line-{lid}-damaged") or 0)
        try:
            grn = record_receipt(po, request.user, quantities)
        except (DomainError, ValueError) as e:
            errors = getattr(e, "fields", {})
            messages.error(request, getattr(e, "message", "Enter whole numbers."))
        else:
            po.refresh_from_db()
            backorder = sum(r["open"] for r in line_progress(po))
            msg = f"{grn.grn_no} recorded. {po.po_no} is {po.get_status_display().lower()}."
            if backorder:
                msg += f" {backorder} unit(s) on backorder."
            messages.success(request, msg)
            return redirect("orders:detail", pk=po.pk)
    return render(request, "orders/grn_form.html", {"po": po, "rows": rows, "errors": errors})
