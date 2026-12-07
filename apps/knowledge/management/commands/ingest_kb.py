"""ingest_kb: parse, chunk, embed and store the approved knowledge documents. Owner: M1.

    python manage.py ingest_kb knowledge_base/          # skips unchanged files (sha256)
    python manage.py ingest_kb knowledge_base/ --force  # re-chunk and re-embed everything
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.knowledge.ingest import IngestError, ingest_directory


class Command(BaseCommand):
    help = "Ingest Markdown/PDF knowledge documents for AI-B."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", default=None, help="Folder with the documents (default: knowledge_base/)")
        parser.add_argument("--force", action="store_true", help="Re-index even when the file is unchanged")

    def handle(self, *args, path=None, force=False, **options):
        path = path or settings.PROCUREHUB["KNOWLEDGE_BASE_DIR"]
        try:
            results = ingest_directory(path, force=force)
        except IngestError as exc:
            raise CommandError(str(exc)) from exc
        failed = 0
        for r in results:
            if r.action == "failed":
                failed += 1
                self.stdout.write(self.style.ERROR(f"  FAILED  {r.path}: {r.error}"))
            else:
                d = r.document
                note = f"  [{d.error}]" if d.error else ""
                self.stdout.write(f"  {r.action:<8} {d.doc_key} v{d.version} ({d.chunk_count} chunks){note}")
        summary = f"{len(results) - failed} documents indexed, {failed} failed"
        self.stdout.write(self.style.SUCCESS(summary) if not failed else self.style.WARNING(summary))
