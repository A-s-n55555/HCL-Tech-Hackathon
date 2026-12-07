"""Connects procurement's requisition_approved signal to issue_po (I-32)."""
from django.dispatch import receiver

from apps.procurement.signals import requisition_approved

from .services import issue_po


@receiver(requisition_approved, dispatch_uid="orders_issue_po")
def on_requisition_approved(sender, requisition, actor=None, **kwargs):
    issue_po(requisition, actor=actor)
