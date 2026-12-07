# Safety and guardrails (deliverable 8)

Where each safety rule is enforced, and the automated test that proves it. Run every test with `pytest`
(fake model, no Ollama needed). Compiled by M3 from section 11 of the design document and the code on `main`.

| Rule | Enforced in | Test |
|---|---|---|
| Company isolation of data and prices | `core/tenancy.py` `for_org()` / `get_for_org_or_404()`; `catalog/pricing.py` only reads the caller's `ContractPrice` rows | `test_contract_isolation`, `test_cross_org_404`, `test_cross_org_requisition_404`, `test_po_cross_org_404` |
| Company isolation of documents | `knowledge/retrieval.py` `visible_documents()` filters organization, audience and date **before** scoring | `test_org_filter`, `test_staff_only_hidden`, `test_retrieval_filters`, `test_org_isolation_end_to_end` |
| Role-based access | `core/permissions.py` `@role_required` on every view (403 page, or 401/403 JSON on `/api/`) | `test_buyer_403`, `test_buyer_cannot_open_inbox`, `test_buyer_cannot_open_invoices` |
| Pending company cannot buy (PH-A5) | `@active_company_required` on catalogue, cart, assistant, requisition create/submit, goods receipt | `test_pending_company_cannot_see_prices`, `test_pending_company_cannot_create` |
| Budget check excl. GST | `procurement/budget.py` `check_budget()` in `create_from_cart`, `submit_requisition` and again at the last approval | `test_budget_check`, `test_budget_block`, `test_budget_block_page` |
| Approval route and auto-approval from data | `procurement/routing.py` `compute_route()` reads `ApprovalRule` rows (matrix 2026.2 is seed data, not code) | `test_route_bands` (7 boundaries), `test_route_off_contract_adds_procurement_manager`, `test_auto_approve_creates_po` |
| No self-approval; reason required | `procurement/services.py` `decide_step()` + DB check constraint `step_reason_required` | `test_self_approval_blocked`, `test_reject_requires_reason`, `test_wrong_approver_refused` |
| Sequential approvals; no double decision | `decide_step()` accepts only the PENDING step and locks it (`select_for_update`) | `test_sequential_then_po`, `test_decide_twice_409` |
| PO + budget commit in one transaction | `orders/services.py` `issue_po()` runs inside the approving `transaction.atomic` (signal I-32); idempotent | `test_sequential_then_po`, `test_po_issue_idempotent` |
| Client prices are never trusted | Requisition lines are re-priced from the contract (I-10); I-31 takes only SKUs and quantities | `test_prefill_prices_from_contract`, `test_prefill_refuses_item_not_on_contract` |
| Received <= ordered | `orders/services.py` `record_receipt()` with `select_for_update` on the PO lines | `test_over_receipt_blocked`, `test_damaged_stays_open` |
| Held invoice cannot be released | `invoices/services.py` `release_invoice()` re-runs the three-way match on the server | `test_release_and_release_on_hold_refused`, `test_release_reruns_match`, `test_release_pages` |
| Pay only what was received | `invoices/matching.py` holds an invoice whose quantity exceeds the accepted (received - damaged) quantity | `test_invoice_more_than_received_held` |
| The model never sets numbers | `assistant/services.py`: prices from `catalog.pricing`; `guard_reason()` replaces reasons that mention money | `test_reason_numbers_stripped`, `test_ungrounded_numbers_are_blocked`, eval case A7 |
| Only real SKUs | REASON schema SKU enum + final mapping against the candidate list | `test_unknown_sku_dropped` |
| Schema-valid output | `ai_core/llm.py` `chat_json()` validates and retries once; final responses validated against `RESPONSE_SCHEMA` / `KB_RESPONSE_SCHEMA` | `test_chat_json_retry_then_invalid`, `test_ai_a_schema`, `test_ai_b_schema`, eval (17/17 schema-valid) |
| Prompt injection | User text inside `<message>`, documents inside `<evidence>`, both declared as data; injected KB line removed at ingestion | `test_injection_document_ignored`, `test_question_injection_stays_in_question_tag`, KB file `delivery-goods-receipt-2026.1.md` |
| PII masking | `ai_core/masking.py` `mask_pii()` before every LLM call, in `AiInteraction` and in `AuditLog` data | `test_mask_pii`, `test_audit_masks_pii_and_is_append_only` |
| AI failure never breaks the journey | AI-A regex fallback + catalogue link; AI-B BM25 + excerpts; views never see exceptions | `test_fallback_llm_down` (both apps), `test_never_raises` |
| Audit trail | `core/audit.py` `audit()` from services: REQ_SUBMITTED, APPROVAL_DECISION, PO_ISSUED, BUDGET_COMMITTED, GRN_RECORDED, INVOICE_HELD, INVOICE_RELEASED | `test_sequential_then_po` checks the events |
| Secrets | `.env` git-ignored; settings read from environment; compose `:?` guards in production | clean-repo check before submission |
| Passwords | Argon2 hasher, generic login error, 8-hour sessions | `test_login_generic_error` |
