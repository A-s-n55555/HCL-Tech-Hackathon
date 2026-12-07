"""Django admin for the knowledge base. Owner: M1."""
from django.contrib import admin

from .models import DocumentChunk, KnowledgeDocument


class DocumentChunkInline(admin.TabularInline):
    model = DocumentChunk
    fields = ("ordinal", "section", "text", "embed_model")
    readonly_fields = fields
    extra = 0
    can_delete = False


@admin.register(KnowledgeDocument)
class KnowledgeDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "version", "doc_type", "organization", "effective_from", "effective_to", "status", "chunk_count")
    list_filter = ("doc_type", "status", "organization")
    search_fields = ("title", "doc_key")
    inlines = [DocumentChunkInline]
