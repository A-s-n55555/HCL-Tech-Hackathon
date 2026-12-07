"""mask_pii, MaskPIIFilter and log_interaction."""
import logging

from apps.ai_core.llm import log_interaction, mask_pii
from apps.ai_core.masking import MaskPIIFilter
from apps.ai_core.models import AiInteraction


def test_mask_pii():
    text = ("GSTIN 36ABCDE1234F1Z5, PAN ABCDE1234F, mail rohan.mehta@meridian-ind.example, "
            "call +91 98765 43210 or 9876543210")
    assert mask_pii(text) == "GSTIN [GSTIN], PAN [PAN], mail [EMAIL], call [MOBILE] or [MOBILE]"


def test_mask_pii_keeps_amounts_dates_and_skus():
    text = "Budget INR 16 lakh (1600000 or 15,06,000), 20 x VL-14 by 16 December 2026, ref 6200"
    assert mask_pii(text) == text
    assert mask_pii("") == "" and mask_pii(None) is None


def test_mask_filter_rewrites_log_records():
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "user %s asked", ("a@b.example",), None)
    assert MaskPIIFilter().filter(record) is True
    assert record.getMessage() == "user [EMAIL] asked"


def test_log_interaction_masks_and_scopes(demo):
    row = log_interaction(demo.rohan, "AI_A", "Mail me at rohan.mehta@meridian-ind.example", {"ok": True},
                          sources=["VL-14"], confidence="", latency_ms=1234.7, status="OK", model_name="fake")
    row = AiInteraction.objects.get(pk=row.pk)
    assert row.question_masked == "Mail me at [EMAIL]"
    assert row.organization == demo.meridian and row.user == demo.rohan
    assert (row.sources, row.latency_ms, row.status) == (["VL-14"], 1234, "OK")
