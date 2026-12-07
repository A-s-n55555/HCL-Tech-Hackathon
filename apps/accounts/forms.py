"""Registration, sign-in and company-admin forms (PH-A1..A3, PH-A6). Owner: M1."""
from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from apps.core.models import CostCenter, Organization, User
from apps.core.validators import validate_gstin, validate_mobile, validate_pan, validate_pin_code

INDIAN_STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Delhi", "Goa", "Gujarat",
    "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra",
    "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
    "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
]
PAYMENT_TERMS = [(30, "Net 30"), (45, "Net 45"), (60, "Net 60")]


class RegistrationForm(forms.Form):
    # Company
    legal_name = forms.CharField(label="Legal name", max_length=200)
    company_type = forms.ChoiceField(label="Company type", choices=Organization.CompanyType.choices)
    gstin = forms.CharField(label="GSTIN", max_length=20, help_text="15 characters, e.g. 36ABCDE1234F1Z5")
    pan = forms.CharField(label="PAN", max_length=12, help_text="Must equal GSTIN characters 3 to 12")
    state = forms.ChoiceField(label="State", choices=[(s, s) for s in INDIAN_STATES])
    address = forms.CharField(label="Registered address", widget=forms.Textarea(attrs={"rows": 2}))
    pin_code = forms.CharField(label="PIN code", max_length=6, validators=[validate_pin_code])
    payment_terms_days = forms.TypedChoiceField(
        label="Requested payment terms", choices=PAYMENT_TERMS, coerce=int, initial=30
    )
    # First user (becomes the company Admin)
    name = forms.CharField(label="Your name", max_length=120)
    designation = forms.CharField(label="Designation", max_length=100, required=False,
                                  help_text="Your job title, e.g. Director or Head of Procurement")
    email = forms.EmailField(label="Work email")
    mobile = forms.CharField(label="Mobile", max_length=15, validators=[validate_mobile])
    password1 = forms.CharField(label="Password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Confirm password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean_gstin(self):
        gstin = self.cleaned_data["gstin"].strip().upper()
        validate_gstin(gstin)
        if Organization.objects.filter(gstin=gstin).exists():
            raise ValidationError("A company with this GSTIN is already registered.", code="duplicate_gstin")
        return gstin

    def clean_pan(self):
        pan = self.cleaned_data["pan"].strip().upper()
        validate_pan(pan)
        return pan

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError("This email is already in use. Sign in instead.", code="duplicate_email")
        return email

    def clean(self):
        data = super().clean()
        gstin, pan = data.get("gstin"), data.get("pan")
        if gstin and pan and gstin[2:12] != pan:
            self.add_error("pan", ValidationError("PAN must match characters 3 to 12 of the GSTIN.", code="pan_mismatch"))
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords do not match.")
        if p1:
            probe = User(email=data.get("email") or "", name=data.get("name") or "")
            try:
                password_validation.validate_password(p1, probe)
            except ValidationError as exc:
                self.add_error("password1", exc)
        return data


class EmailAuthenticationForm(AuthenticationForm):
    """Email + password. One generic error message that never says which field was wrong (PH-A3)."""

    username = forms.EmailField(label="Work email", widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}))
    error_messages = {
        "invalid_login": "The email or password is incorrect.",
        "inactive": "The email or password is incorrect.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class AddUserForm(forms.Form):
    """Company admin adds a user to their own company (PH-A6, simulated invite)."""

    name = forms.CharField(max_length=120)
    email = forms.EmailField()
    designation = forms.CharField(max_length=100, required=False, help_text="Job title, e.g. Head of IT")
    mobile = forms.CharField(max_length=15, required=False, validators=[validate_mobile])
    role = forms.ChoiceField(choices=User.Role.choices)
    approver_type = forms.ChoiceField(choices=[("", "-")] + list(User.ApproverType.choices), required=False)
    cost_center = forms.ModelChoiceField(queryset=CostCenter.objects.none(), required=False)
    password = forms.CharField(strip=False, widget=forms.PasswordInput, help_text="Temporary password to share with the user")

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = organization
        self.fields["cost_center"].queryset = CostCenter.objects.for_org(organization)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError("This email is already in use.")
        return email

    def clean(self):
        data = super().clean()
        if data.get("role") == User.Role.APPROVER and not data.get("approver_type"):
            self.add_error("approver_type", "Choose the approver type for an approver.")
        if data.get("password"):
            try:
                password_validation.validate_password(data["password"])
            except ValidationError as exc:
                self.add_error("password", exc)
        return data
