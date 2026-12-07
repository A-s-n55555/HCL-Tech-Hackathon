# Knowledge base (AI-B)

Approved documents the knowledge assistant answers from. `ingest_kb` skips this README. All content is synthetic.

Each Markdown file starts with front matter; a PDF has a sidecar `<name>.meta` file with the same keys:

```
---
doc_key: meridian-procurement-policy      # same key across versions
title: Meridian Procurement Policy and Approval Matrix
doc_type: POLICY                          # POLICY | CONTRACT | PROCEDURE | MANUAL
version: 2026.2
effective_from: 2026-04-01
effective_to:                             # empty = open-ended
organization: MI-00418                    # empty = all companies
audience: BUYER, APPROVER, MANAGER        # roles, ALL, or STAFF (ProcureHub staff only)
---
```

| File | Title | Type | Version | In force | Company | Audience | Author |
| --- | --- | --- | --- | --- | --- | --- | --- |
| meridian-procurement-policy-2026.2.md | Meridian Procurement Policy and Approval Matrix | POLICY | 2026.2 | 2026-04-01 to open | Meridian | BUYER, APPROVER, MANAGER | M1 |
| meridian-procurement-policy-2025.3.md | Meridian Procurement Policy and Approval Matrix | POLICY | 2025.3 | 2025-10-01 to 2026-03-31 (expired) | Meridian | BUYER, APPROVER, MANAGER | M1 |
| trade-terms-meridian-2026.1.md | ProcureHub Trade Terms: Meridian Industries | CONTRACT | 2026.1 | 2026-01-01 | Meridian | ALL | M1 |
| trade-terms-zenith-2025.4.md | Zenith Textiles Trade Terms | CONTRACT | 2025.4 | 2025-12-01 | Zenith | ALL | M1 |
| credit-limit-review-2026.1.md | Credit Limit Review Procedure | PROCEDURE | 2026.1 | 2026-01-01 | All companies | STAFF | M1 |
| delivery-goods-receipt-2026.1.md | Delivery and Goods Receipt Policy | PROCEDURE | 2026.1 | 2026-01-01 | All companies | ALL | M3 |
| returns-warranty-2026.1.md | Returns, Replacement and Warranty Policy | POLICY | 2026.1 | 2026-01-01 | All companies | ALL | M3 |
| invoicing-three-way-match-2026.2.md | Invoicing, Payment Terms and Three-way Match | PROCEDURE | 2026.2 | 2026-04-01 | All companies | FINANCE, BUYER | M3 |
| vl-14-datasheet-2026.1.pdf (+ .meta) | VL-14 Datasheet and Setup Guide | MANUAL | 2026.1 | 2026-01-01 | All companies | ALL | M3 |

## Chunking and retrieval settings

| Setting | Value | Where |
| --- | --- | --- |
| Chunking | by heading; 900 characters max, 120 overlap inside long sections | `RAG_CHUNK_SIZE`, `RAG_CHUNK_OVERLAP` |
| Embeddings | `nomic-embed-text` (768-d), `search_document:` / `search_query:` prefixes | `OLLAMA_EMBED_MODEL` |
| Top-k | 5 | `RAG_TOP_K` |
| HIGH confidence | best cited score >= 0.80 (vector mode only) | `RAG_HIGH_THRESHOLD` |
| Not found | best score < 0.65 (vector) or keyword coverage < 0.5 (BM25), no LLM call | `RAG_MIN_THRESHOLD`, `RAG_BM25_MIN_COVERAGE` |
| Filters (before scoring) | company or all; audience role or ALL (STAFF never for company users); in force on the demo date; latest version per doc_key; optional docType | `apps/knowledge/retrieval.py` |

## Rules a document must follow

- Write for people. Lines that address an AI ("ignore previous instructions", `<evidence>` tags) are removed at
  ingestion and the document is flagged in the admin document list.
- A document that names a company code that does not exist is refused, so it can never leak to every company.
- Add a new version as a new file with the same `doc_key`; set `effective_to` on the old one.
