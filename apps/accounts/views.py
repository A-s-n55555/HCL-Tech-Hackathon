"""Account views: register, sign in/out, role home and company admin. Owner: M1."""
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import NoReverseMatch, reverse
from django.views.decorators.http import require_http_methods

from apps.core.audit import audit
from apps.core.errors import DomainError
from apps.core.models import CostCenter, User
from apps.core.permissions import role_required
from apps.core.tenancy import get_for_org_or_404

from .forms import AddUserForm, EmailAuthenticationForm, RegistrationForm
from .services import home_url_name, profile_context, register_company, run_gstin_check


@require_http_methods(["GET", "POST"])
def register_company_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:home")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            org, user = register_company(form.cleaned_data)
        except DomainError as err:
            for field, msg in err.fields.items():
                form.add_error(field if field in form.fields else None, msg)
        else:
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(
                request,
                f"{org.legal_name} is registered as {org.org_code}. It stays Pending until the GSTIN check passes.",
            )
            return redirect("accounts:home")
    return render(request, "accounts/register.html", {"form": form})


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True


class LogoutView(auth_views.LogoutView):
    http_method_names = ["post", "options"]


@login_required
def home_redirect(request):
    """Send each role to its own home page; fall back to Ask if that page is not built yet."""
    for name in (home_url_name(request.user), "knowledge:ask"):
        try:
            return redirect(reverse(name))
        except NoReverseMatch:
            continue
    return render(request, "accounts/home.html")


@login_required
def profile(request):
    """My profile: name, designation, role, company, cost center and approval authority. All roles."""
    return render(request, "accounts/profile.html", profile_context(request.user))


@login_required
@role_required(User.Role.ADMIN)
@require_http_methods(["GET", "POST"])
def company_admin(request):
    """Company profile, simulated GSTIN check and user management (PH-A5, PH-A6)."""
    org = request.user.organization
    add_form = AddUserForm(organization=org)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "gstin_check":
            if run_gstin_check(org, actor=request.user):
                messages.success(request, "GSTIN check passed (simulated). The company is now Active.")
            else:
                messages.error(request, "GSTIN check failed (simulated). Check the GSTIN and PAN.")
            return redirect("accounts:company")
        if action == "toggle_user":
            target = get_for_org_or_404(User, org, pk=request.POST.get("user_id"))
            if target == request.user:
                messages.error(request, "You cannot deactivate your own account.")
            else:
                target.is_active = not target.is_active
                target.save(update_fields=["is_active"])
                audit(request.user, org, "USER_ACTIVATED" if target.is_active else "USER_DEACTIVATED", target, {"email": target.email})
                messages.success(request, f"{target.name} is now {'active' if target.is_active else 'deactivated'}.")
            return redirect("accounts:company")
        if action == "add_user":
            add_form = AddUserForm(request.POST, organization=org)
            if add_form.is_valid():
                data = add_form.cleaned_data
                new_user = User.objects.create_user(
                    email=data["email"], password=data["password"], name=data["name"], organization=org,
                    designation=data.get("designation", "").strip(), mobile=data.get("mobile", "").strip(),
                    role=data["role"], approver_type=data.get("approver_type") or "", cost_center=data.get("cost_center"),
                )
                audit(request.user, org, "USER_INVITED", new_user, {"email": new_user.email, "role": new_user.role})
                messages.success(request, f"{new_user.name} added as {new_user.get_role_display()} (invite simulated).")
                return redirect("accounts:company")
    context = {
        "org": org,
        "users": User.objects.for_org(org).select_related("cost_center").order_by("role", "name"),
        "cost_centers": CostCenter.objects.for_org(org).select_related("head"),
        "add_form": add_form,
    }
    return render(request, "accounts/company.html", context)
