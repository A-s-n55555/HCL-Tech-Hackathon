"""Knowledge seed: ingest knowledge_base/ (runs last, after companies exist). Owner: M1."""
from django.conf import settings

from .ingest import ingest_directory


def seed(ctx):
    results = ingest_directory(settings.PROCUREHUB["KNOWLEDGE_BASE_DIR"], force=True)
    ok = [r for r in results if r.action != "failed"]
    for r in results:
        if r.action == "failed":
            ctx.log(f"knowledge: FAILED {r.path}: {r.error}")
    ctx.log(f"knowledge: {len(ok)} documents, {sum(r.document.chunk_count for r in ok)} chunks")
