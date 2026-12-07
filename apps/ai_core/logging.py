"""AI audit logging (owner M2): log_interaction() is the only writer of AiInteraction."""
from .masking import mask_pii
from .models import AiInteraction


def log_interaction(user, module, question, response, *, sources, confidence, latency_ms, status, model_name=""):
    organization = getattr(user, "organization", None) if user is not None else None
    return AiInteraction.objects.create(
        user=user if getattr(user, "pk", None) else None,
        organization=organization,
        module=module,
        question_masked=mask_pii(question or ""),
        response_json=response,
        sources=sources or [],
        confidence=confidence or "",
        latency_ms=max(int(latency_ms), 0),
        status=status,
        model_name=(model_name or "")[:60],
    )
