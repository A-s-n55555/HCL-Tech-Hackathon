"""AI-B JSON endpoints. Owner: M1.

POST /api/ai/knowledge/ask/          {question, filters?: {docType}}  -> AI-B response
POST /api/ai/knowledge/follow-up/    {interactionId} or {question}    -> {status: QUEUED, ...}
GET  /api/ai/knowledge/documents/                                     -> documents (ADMIN)
POST /api/ai/knowledge/documents/<id>/reindex/                        -> re-chunk + re-embed (ADMIN)
"""
import json
from pathlib import Path

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from apps.core.audit import audit
from apps.core.models import User
from apps.core.permissions import api_error, api_login_required, role_required

from .answer import MAX_QUESTION_CHARS, ask_question
from .ingest import IngestError, ingest_file_with_action
from .models import KnowledgeDocument

HISTORY_KEY = "kb_history"        # last two questions (PH-I7)
UNANSWERED_KEY = "kb_unanswered"  # interaction id -> question, for the follow-up offer
ALL_ROLES = tuple(User.Role.values)


def _json_body(request):
    try:
        body = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return None
    return body if isinstance(body, dict) else None


@require_POST
@api_login_required
@role_required(*ALL_ROLES)
def ask(request):
    body = _json_body(request)
    if body is None:
        return api_error("BAD_REQUEST", "Request body must be JSON.", 400)
    question = body.get("question")
    if not isinstance(question, str) or not question.strip():
        return api_error("BAD_REQUEST", "A question is required.", 400, {"question": "Type a question."})
    if len(question) > MAX_QUESTION_CHARS:
        return api_error("VALIDATION_ERROR", "The question is too long.", 422,
                         {"question": f"Use at most {MAX_QUESTION_CHARS} characters."})
    filters = body.get("filters") or {}
    if not isinstance(filters, dict):
        return api_error("VALIDATION_ERROR", "filters must be an object.", 422, {"filters": "Invalid filters."})
    doc_type = filters.get("docType")
    if doc_type not in (None, "") and str(doc_type).upper() not in KnowledgeDocument.DocType.values:
        return api_error("VALIDATION_ERROR", "Unknown document type.", 422,
                         {"docType": f"Use one of {', '.join(KnowledgeDocument.DocType.values)}."})

    history = request.session.get(HISTORY_KEY, [])
    response = ask_question(request.user, question, history=history, filters={"docType": doc_type})

    request.session[HISTORY_KEY] = (history + [question.strip()])[-2:]
    if response["followUpRequired"]:
        unanswered = request.session.get(UNANSWERED_KEY, {})
        unanswered[str(response["interactionId"])] = question.strip()
        request.session[UNANSWERED_KEY] = dict(list(unanswered.items())[-10:])
    return JsonResponse(response)


@require_POST
@api_login_required
@role_required(*ALL_ROLES)
def follow_up(request):
    """Send an unanswered question to the account manager (simulated): audit entry AI_B_FOLLOW_UP."""
    body = _json_body(request)
    if body is None:
        return api_error("BAD_REQUEST", "Request body must be JSON.", 400)
    unanswered = request.session.get(UNANSWERED_KEY, {})
    question = unanswered.get(str(body.get("interactionId")))
    if question is None:
        return api_error("NOT_FOUND", "Not found.", 404)
    audit(request.user, request.user.organization, "AI_B_FOLLOW_UP",
          ("ai_interaction", body.get("interactionId") or ""), {"question": question})
    return JsonResponse({"status": "QUEUED", "message": "Sent to your account manager (simulated)."})


def _doc_json(doc):
    return {
        "id": doc.pk, "docKey": doc.doc_key, "title": doc.title, "docType": doc.doc_type, "version": doc.version,
        "effectiveFrom": doc.effective_from.isoformat(),
        "effectiveTo": doc.effective_to.isoformat() if doc.effective_to else None,
        "organization": doc.organization.org_code if doc.organization else None,
        "audience": doc.audience, "status": doc.status, "chunkCount": doc.chunk_count,
        "indexedAt": doc.indexed_at.isoformat() if doc.indexed_at else None, "note": doc.error,
    }


def _admin_docs(user):
    return (KnowledgeDocument.objects.filter(organization__isnull=True)
            | KnowledgeDocument.objects.filter(organization=user.organization)).select_related("organization")


@require_GET
@api_login_required
@role_required(User.Role.ADMIN)
def documents(request):
    return JsonResponse({"documents": [_doc_json(d) for d in _admin_docs(request.user).order_by("doc_key", "-effective_from")]})


@require_POST
@api_login_required
@role_required(User.Role.ADMIN)
def reindex(request, pk):
    doc = _admin_docs(request.user).filter(pk=pk).first()
    if doc is None:
        return api_error("NOT_FOUND", "Not found.", 404)
    path = Path(settings.PROCUREHUB["KNOWLEDGE_BASE_DIR"]) / doc.source_file
    if not path.exists():
        return api_error("INVALID_STATE", "The source file is no longer in the knowledge base folder.", 409)
    try:
        result = ingest_file_with_action(path, force=True)
    except IngestError as exc:
        return api_error("VALIDATION_ERROR", str(exc), 422)
    audit(request.user, request.user.organization, "KB_REINDEXED", result.document, {"chunks": result.document.chunk_count})
    return JsonResponse({"document": _doc_json(result.document), "action": result.action})
