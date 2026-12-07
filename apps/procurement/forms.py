"""Requisition and approval-decision forms. Owner: M3."""
from django import forms

from apps.core import clock
from apps.core.models import CostCenter


class DateInput(forms.DateInput):
    input_type = "date"


class RequisitionForm(forms.Form):
    cost_center = forms.ModelChoiceField(queryset=CostCenter.objects.none())
    delivery_location = forms.CharField(max_length=120)
    required_by = forms.DateField(widget=DateInput)
    justification = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cost_center"].queryset = CostCenter.objects.for_org(user.organization).order_by("code")
        if user.cost_center_id and not self.is_bound:
            self.initial.setdefault("cost_center", user.cost_center_id)

    def clean_required_by(self):
        d = self.cleaned_data["required_by"]
        if d <= clock.today():
            raise forms.ValidationError("Choose a date after today.")
        return d


class DecisionForm(forms.Form):
    decision = forms.ChoiceField(choices=[("APPROVE", "Approve"), ("REJECT", "Reject"), ("SEND_BACK", "Send back")])
    comment = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def clean(self):
        data = super().clean()
        if data.get("decision") in ("REJECT", "SEND_BACK") and not (data.get("comment") or "").strip():
            self.add_error("comment", "A reason is required to reject or send back.")
        return data
