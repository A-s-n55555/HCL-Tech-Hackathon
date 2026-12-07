"""AI-B knowledge base: approved documents and their chunks. Owner: M1.

Organization and audience filters sit on the document; retrieval applies them before scoring.
"""
from django.db import models


class KnowledgeDocument(models.Model):
    class DocType(models.TextChoices):
        POLICY = "POLICY", "Policy"
        CONTRACT = "CONTRACT", "Contract"
        PROCEDURE = "PROCEDURE", "Procedure"
        MANUAL = "MANUAL", "Manual"

    class Status(models.TextChoices):
        UPLOADED = "UPLOADED", "Uploaded"
        INDEXED = "INDEXED", "Indexed"
        FAILED = "FAILED", "Failed"

    doc_key = models.SlugField(max_length=60)
    title = models.CharField(max_length=200)
    doc_type = models.CharField(max_length=10, choices=DocType.choices)
    version = models.CharField(max_length=10)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    # Null = applies to every company
    organization = models.ForeignKey(
        "core.Organization", on_delete=models.CASCADE, null=True, blank=True, related_name="knowledge_documents"
    )
    # ["BUYER", "APPROVER"], ["ALL"] or ["STAFF"] (STAFF never matches a company user)
    audience = models.JSONField(default=list)
    source_file = models.CharField(max_length=200)
    sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.UPLOADED)
    chunk_count = models.PositiveIntegerField(default=0)
    indexed_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["doc_key", "-effective_from"]
        constraints = [
            models.UniqueConstraint(fields=["doc_key", "version"], name="uniq_kdoc_key_version"),
        ]

    def __str__(self):
        return f"{self.title} v{self.version}"


class DocumentChunk(models.Model):
    document = models.ForeignKey(KnowledgeDocument, on_delete=models.CASCADE, related_name="chunks")
    ordinal = models.PositiveIntegerField()
    section = models.CharField(max_length=200)
    text = models.TextField()
    # 768 floats from nomic-embed-text; null when embedding failed (BM25 fallback is used)
    embedding = models.JSONField(null=True, blank=True)
    embed_model = models.CharField(max_length=60, blank=True)

    class Meta:
        ordering = ["document_id", "ordinal"]
        constraints = [
            models.UniqueConstraint(fields=["document", "ordinal"], name="uniq_chunk_doc_ordinal"),
        ]

    def __str__(self):
        return f"{self.document.doc_key}#{self.ordinal} {self.section}"
