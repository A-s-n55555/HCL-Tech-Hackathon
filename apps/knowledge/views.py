"""AI-B pages: Ask ProcureHub and the admin document list. Owner: M1."""
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.core import clock
from apps.core.models import User
from apps.core.permissions import role_required

from .models import KnowledgeDocument
from .retrieval import visible_documents

EXAMPLE_QUESTIONS = [
    "Who needs to approve an order of INR 15 lakh?",
    "What are our payment terms?",
    "How many days do we have to raise a goods receipt?",
    "Can I return unopened laptops, and what does it cost?",
    "Why was an invoice put on hold?",
    "Can we pay by letter of credit?",
]


@login_required
def ask_page(request):
    docs = sorted(visible_documents(request.user), key=lambda d: d.title)
    return render(request, "knowledge/ask.html", {
        "examples": EXAMPLE_QUESTIONS,
        "doc_types": KnowledgeDocument.DocType.choices,
        "visible_docs": docs,
    })


@login_required
@role_required(User.Role.ADMIN)
def document_list(request):
    today = clock.today()
    org = request.user.organization
    docs = KnowledgeDocument.objects.filter(organization__isnull=True) | KnowledgeDocument.objects.filter(organization=org)
    rows = []
    for doc in docs.order_by("doc_key", "-effective_from"):
        in_force = doc.effective_from <= today and (doc.effective_to is None or doc.effective_to >= today)
        rows.append({"doc": doc, "in_force": in_force})
    return render(request, "knowledge/documents.html", {"rows": rows, "today": today})
