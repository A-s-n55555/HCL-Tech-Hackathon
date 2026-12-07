"""AI-B retrieval: metadata filter BEFORE scoring, then cosine top-k (numpy) or BM25 fallback. Owner: M1.

Filters (PH-I6, design 8.4 step 4):
  * organization is the user's company or null (another company's trade terms are never scored)
  * audience contains the user's role or ALL; STAFF documents never match a company user
  * effective_from <= as_of <= effective_to (an expired policy is never used)
  * only the latest in-force version per doc_key
  * optional docType filter
"""
import logging
import re
from dataclasses import dataclass, field

import numpy as np
from django.conf import settings
from django.db.models import Q

from apps.core import clock

from . import gateway
from .models import DocumentChunk, KnowledgeDocument

log = logging.getLogger(__name__)

STOPWORDS = set(
    "a an and are as at be by can could do does for from has have how i if in is it its me my of on or our "
    "please should so that the their them then there these this to us was we what when where which who whom "
    "why will with would you your any about am been being did get got into just more most much need needs "
    "not only other over same some such than too very".split()
)
TOKEN_RE = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*")
FOLLOW_UP_RE = re.compile(r"^\s*(and|what about|how about|also|for|then)\b", re.I)


@dataclass
class ScoredChunk:
    chunk: DocumentChunk
    score: float


@dataclass
class RetrievalResult:
    chunks: list[ScoredChunk] = field(default_factory=list)
    mode: str = "none"  # vector | bm25 | none
    best_score: float = 0.0
    query: str = ""
    documents_considered: int = 0


SUFFIXES = ("ations", "ation", "ings", "ing", "ers", "er", "ed", "es", "al", "s")


def stem(token: str) -> str:
    """Tiny suffix stripper so approve/approved/approval/approver all match ('approv')."""
    if token.isdigit() or len(token) <= 4:
        return token
    for suffix in SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            token = token[: -len(suffix)]
            break
    return token[:-1] if token.endswith("e") and len(token) > 4 else token


def tokenize(text: str) -> list[str]:
    tokens = TOKEN_RE.findall((text or "").lower().replace(",", ""))
    return [stem(t) for t in tokens if t not in STOPWORDS and (len(t) > 1 or t.isdigit())]


def user_can_see(document: KnowledgeDocument, user) -> bool:
    org = getattr(user, "organization", None)
    if document.organization_id is not None and (org is None or document.organization_id != org.pk):
        return False
    audience = {a.upper() for a in (document.audience or [])}
    if "STAFF" in audience:
        # Platform staff only (no company). A company user, even a company admin, never sees STAFF documents.
        return bool(getattr(user, "is_staff", False)) and org is None
    return "ALL" in audience or getattr(user, "role", None) in audience


def visible_documents(user, *, as_of=None, filters: dict | None = None) -> list[KnowledgeDocument]:
    as_of = as_of or clock.today()
    filters = filters or {}
    org = getattr(user, "organization", None)
    org_filter = Q(organization__isnull=True) | (Q(organization=org) if org is not None else Q(pk__in=[]))
    qs = KnowledgeDocument.objects.filter(org_filter, status=KnowledgeDocument.Status.INDEXED, effective_from__lte=as_of)
    doc_type = (filters.get("docType") or "").upper()
    if doc_type:
        qs = qs.filter(doc_type=doc_type)
    latest: dict[str, KnowledgeDocument] = {}
    for doc in qs:
        if doc.effective_to is not None and doc.effective_to < as_of:
            continue
        if not user_can_see(doc, user):
            continue
        current = latest.get(doc.doc_key)
        if current is None or (doc.effective_from, doc.version) > (current.effective_from, current.version):
            latest[doc.doc_key] = doc
    return list(latest.values())


def is_follow_up(question: str) -> bool:
    return bool(FOLLOW_UP_RE.match(question)) or len(question.split()) <= 3


def build_query(question: str, history=(), *, force: bool = False) -> str:
    """Follow-ups ('and above 25 lakh?') are expanded with the previous question (PH-I7)."""
    history = [h for h in (history or []) if h]
    if history and (force or is_follow_up(question)):
        return f"{history[-1]} {question}"
    return question


def _cosine_top_k(query_vec, chunks, k):
    matrix = np.asarray([c.embedding for c in chunks], dtype=np.float32)
    q = np.asarray(query_vec, dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1) * (np.linalg.norm(q) or 1.0)
    norms[norms == 0] = 1.0
    scores = (matrix @ q) / norms
    order = np.argsort(-scores)[:k]
    return [ScoredChunk(chunks[i], float(scores[i])) for i in order]


def _bm25_top_k(query, chunks, k):
    """BM25 ranking; the reported score is keyword coverage (0-1) so thresholds stay meaningful."""
    from rank_bm25 import BM25Okapi

    q_tokens = tokenize(query)
    if not q_tokens:
        return []
    corpus = [tokenize(f"{c.section} {c.text}") for c in chunks]
    bm25 = BM25Okapi([doc or ["_empty_"] for doc in corpus])
    raw = bm25.get_scores(q_tokens)
    unique_q = set(q_tokens)
    scored = []
    for chunk, tokens, s in zip(chunks, corpus, raw):
        coverage = len(unique_q & set(tokens)) / len(unique_q)
        scored.append((float(s), coverage, chunk))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [ScoredChunk(chunk, round(cov, 4)) for s, cov, chunk in scored[:k] if cov > 0]


def retrieve(user, question: str, *, as_of=None, k: int | None = None, filters: dict | None = None,
             history=()) -> RetrievalResult:
    """Retrieve for the question; a standalone question that finds nothing is retried with the previous one."""
    result = _retrieve(user, build_query(question, history), as_of=as_of, k=k, filters=filters)
    expanded = build_query(question, history, force=True)
    if expanded != result.query and result.best_score < min_threshold(result.mode):
        retry = _retrieve(user, expanded, as_of=as_of, k=k, filters=filters)
        if retry.best_score >= min_threshold(retry.mode):
            return retry
    return result


def _retrieve(user, query: str, *, as_of=None, k=None, filters=None) -> RetrievalResult:
    k = k or settings.AI["RAG_TOP_K"]
    docs = visible_documents(user, as_of=as_of, filters=filters)
    result = RetrievalResult(query=query, documents_considered=len(docs))
    if not docs:
        return result
    chunks = list(DocumentChunk.objects.filter(document__in=docs).select_related("document"))
    if not chunks:
        return result

    # Vectors only when every chunk was embedded by the model now configured (re-run ingest_kb --force after
    # switching models). The fake provider's hashing vectors carry no meaning, so it uses BM25.
    current_model = gateway.embed_model_name()
    have_vectors = (
        settings.AI["PROVIDER"] != "fake"
        and all(c.embedding and c.embed_model == current_model for c in chunks)
        and len({len(c.embedding) for c in chunks}) == 1
    )
    if have_vectors:
        try:
            query_vec = gateway.embed([query], kind="query")[0]
            if len(query_vec) == len(chunks[0].embedding):
                result.chunks = _cosine_top_k(query_vec, chunks, k)
                result.mode = "vector"
        except (gateway.LLMUnavailable, gateway.LLMInvalidOutput, IndexError) as exc:
            log.warning("Query embedding failed (%s); using BM25", exc)
    if result.mode != "vector":
        result.chunks = _bm25_top_k(query, chunks, k)
        result.mode = "bm25"
    result.best_score = max((c.score for c in result.chunks), default=0.0)
    return result


def min_threshold(mode: str) -> float:
    return settings.AI["RAG_MIN_THRESHOLD"] if mode == "vector" else settings.AI["RAG_BM25_MIN_COVERAGE"]
