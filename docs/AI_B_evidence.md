# AI-B evidence: Ask ProcureHub (deliverable 7)

Measured by M3 with `scripts/ai_eval.py` on Ollama (`qwen2.5-coder:3b` + `nomic-embed-text`) after
`seed_demo --reset` (which also ingests `knowledge_base/`). Full table: `docs/eval_results.md`.

## Results (10 AI-B cases)

| Metric | Target | Result |
|---|---|---|
| Schema-valid response (`KB_RESPONSE_SCHEMA`) | 100% | 10/10 (100%) |
| Retrieval hit (answer found when expected) | >= 90% | 7/7 (100%) |
| Citation precision (expected source cited first) | >= 90% | 6/7 (86%) |
| Correct "not found" | 100% | 2/3 (67%) |
| Isolation leaks (other company's terms) | 0 | 0 (B3 Meridian Net 30, B4 Zenith Net 45) |
| Expired version cited | 0 | 0 |
| Latency p50 / p95 | <= 10 s / 20 s | 0.6 s / 0.9 s |
| Cases passed | | 8/10 |

M3's knowledge-base documents were answered correctly: damaged goods 48 hours (B7, delivery and goods
receipt 2026.1), price tolerance 1% (B8, invoicing 2026.2) and VL-14 warranty 3 years (B9, from the PDF datasheet).

## What failed and why

| Case | Question | What happened | Owner / suggested fix |
|---|---|---|---|
| B1 | Who needs to approve an order of INR 15 lakh? | Cited the "Time limits" section of the approval policy instead of "Approval matrix"; the answer missed "Finance controller" | M1: add the amount bands as text near the matrix heading, or boost table chunks in ranking |
| B6 | Can we pay suppliers in cryptocurrency? | Answered from the payment-terms chunk instead of "not found" | M1: raise the not-found similarity threshold (design risk R11) |

## Guardrails proved by tests (fake model, `pytest`)

`test_org_filter`, `test_staff_only_hidden`, `test_retrieval_filters`, `test_injection_document_ignored`,
`test_ai_b_schema`, `test_fallback_llm_down`. The prompt-injection line planted in
`delivery-goods-receipt-2026.1.md` is removed at ingestion and never reaches the model.

Note: with the fake provider (hashing embeddings, used in CI), every AI-B case returns "not found"; that is
expected and is why the numbers above come from the real Ollama run.
