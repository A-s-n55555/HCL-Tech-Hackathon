"""Document numbering (I-04). Owner: M1.

next_number('PO-MI-26', 'PO-MI-26-{n:05d}') -> 'PO-MI-26-00795' when last_value was 794.
The row is locked with select_for_update(), so two requests never receive the same number.
Call it inside the transaction that creates the document (ATOMIC_REQUESTS is on for views).
"""
from django.db import transaction

from .models import DocumentSequence


def next_number(key: str, fmt: str) -> str:
    with transaction.atomic():
        seq, _ = DocumentSequence.objects.select_for_update().get_or_create(key=key, defaults={"last_value": 0})
        seq.last_value += 1
        seq.save(update_fields=["last_value"])
        return fmt.format(n=seq.last_value)


def peek_next(key: str, fmt: str) -> str:
    """The number the next call would return (for previews only; not reserved)."""
    seq = DocumentSequence.objects.filter(key=key).first()
    return fmt.format(n=(seq.last_value if seq else 0) + 1)
