"""I-32: procurement never imports orders; orders listens to this signal."""
from django.dispatch import Signal

# send(sender=Requisition, requisition=req, actor=user). Receivers run inside the approving transaction.
requisition_approved = Signal()
