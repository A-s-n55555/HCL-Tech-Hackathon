
# M3 guide: what was built and how it works (your personal notes, not committed)

This file is git-ignored (listed in `.git/info/exclude`), so it stays on your machine only.

## 1. Your role in one line

You are M3: the **requisition-to-pay** part (buy request -> approvals -> purchase order -> goods receipt -> invoice
check -> release for payment), plus QA, the AI evaluation and the evidence documents.

## 2. How to run it

```bash
cd /data/nishant/rishabh/HCL_rishabh
source .venv/bin/activate
python manage.py migrate
python manage.py seed_demo --reset      # demo data for everyone (M1, M2, M3)
python manage.py runserver              # open http://127.0.0.1:8000
pytest apps/procurement apps/orders apps/invoices   # your 46 tests
pytest                                  # whole project (271 pass, 2 old M2 tests fail - see section 9)
bash scripts/smoke.sh                   # quick page check
python scripts/ai_eval.py               # AI evaluation (needs Ollama running)
```

Logins (password `Demo@1234`): Rohan = buyer, Suresh = department head, Kavita = finance controller,
Neeraj = finance.

## 3. The story, step by step (what happens when a buyer orders)

1. **Cart -> requisition.** Rohan fills the cart (M2's code) and clicks *Create requisition*.
   `procurement/services.py: create_from_cart()` copies the cart lines, re-reads the **contract price** (never
   the browser's price), and checks the budget.
2. **Budget check.** `procurement/budget.py: check_budget()` compares the total **without GST** to the cost
   centre's remaining budget. Too much -> red error, nothing saved (scenario 7).
3. **Submit and route.** `submit_requisition()` calls `routing.py: compute_route()`, which reads the
   `ApprovalRule` rows (approval matrix 2026.2) and builds the approver steps:
   - small orders (< 50,000) -> auto-approved
   - bigger ones -> department head, then finance controller, then CFO for very large
   - off-contract item -> procurement manager added.
4. **Approve / reject.** `decide_step()` lets only the right person decide the current step. Blocks:
   approving your own request, deciding twice (409), rejecting without a reason. At the **last** approval the
   budget is checked again.
5. **PO is created automatically.** The last approval sends the signal `requisition_approved` (I-32).
   `orders/receivers.py` hears it and calls `orders/services.py: issue_po()` -> PO-MI-26-00795. The budget is
   committed in the same database transaction. Calling it twice does not make two POs (idempotent).
6. **Goods receipt (GRN).** Rohan records what arrived: `record_receipt()`. You cannot receive more than
   ordered; damaged units do not count as received; whatever is missing stays on backorder.
7. **Invoice three-way match.** `invoices/matching.py` compares **PO price x received quantity x invoice**.
   Price off by more than 1% (setting `PRICE_TOLERANCE_PCT`) or billed qty > received -> ON_HOLD.
8. **Release.** Neeraj clicks *Release*. `release_invoice()` re-runs the match on the server, so a held invoice
   can never be released by a trick. Held ones can be resolved by credit note or by querying the supplier.

## 4. Where everything is

| Folder / file                                | What it does                                                                              |
| -------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `apps/procurement/`                        | requisitions, budget (I-30), approval routing, approvals inbox, AI hand-off (I-31)        |
| `apps/procurement/templatetags/m3_tags.py` | small template helpers (status badge colours, labels)                                     |
| `apps/procurement/tests/fixtures.py`       | shared test setup for all 3 M3 apps                                                       |
| `apps/orders/`                             | purchase orders, goods receipts, the signal receiver (I-32), PO lines for matching (I-33) |
| `apps/invoices/`                           | invoices, three-way match, release, tiles on the finance page                             |
| `templates/procurement                       | orders                                                                                    |
| `knowledge_base/` (your 4 files)           | delivery rules, returns/warranty, invoicing, VL-14 PDF datasheet (+ `.meta`)            |
| `scripts/ai_eval.py` + `eval_cases.json` | runs 17 test questions against AI-A and AI-B and writes `docs/eval_results.md`          |
| `scripts/smoke.sh`                         | opens every page as each role and checks it loads                                         |
| `docs/*.md`                                | evidence: AI-A, AI-B, safety table, AI usage log, demo script, eval results               |

## 5. The interfaces you own (other members call these)

- **I-30** `check_budget(cost_center, amount)` - M2 used to have a stand-in; yours replaces it.
- **I-31** `prefill_requisition_from_lines(user, lines)` - AI-A's *Add to requisition* button.
- **I-32** signal `requisition_approved` -> PO.
- **I-33** `po_lines_for_match(po)` - used by the invoice match.

## 6. Demo numbers to remember

- REQ-2026-0457 = 15,06,000 (20 each of 4 items) -> route Suresh then Kavita -> PO-MI-26-00795.
- 40 x VL-14 = 21,08,000 > budget 18,50,000 -> blocked.
- Invoices: 7731 MATCHED 14,53,760 (due 23 Dec); 7742 ON HOLD 1,80,540 (+2.0%); 7758 partial 87,792.
- Tiles: open 17,22,092 / ready 15,41,552 / hold 1,80,540.
  Your demo slot is 1:45-3:15 - the exact clicks are in `docs/demo_script.md`.

## 7. AI evaluation result (real Ollama)

12/17 cases passed. Schema 100%, no leaks, no fake prices, fast (~1 s).

- A1/A6/A7 fail: M2's extraction invents price limits copied from its prompt example -> tell M2.
- B1 cites the wrong section, B6 should say "not found" -> tell M1.

## 8. Things I fixed while connecting to M1/M2's real code

- `get_for_org_or_404` needs the **model**, not a queryset.
- Draft requisitions no longer compute the route (M2's tests have no approval rules); route is set on submit.
- Date field shows as a date picker (`input_type="date"`).
- A failed release rolls back, so the test now checks for 409 + "not released".

## 9. Things to tell the team

- Two M2 tests (`test_page_renders_with_examples_and_no_requisition_button`,
  `test_add_to_requisition_hidden_until_m3_provides_i31`) assert that M3 is **not** there yet. Now that M3 exists
  they fail; M2 should update/delete them. You did not touch M2's files.
- Your branch `feat/m3-req-to-pay` is built on top of M2's branch (which already has M1). Merge order: M1, M2, M3.

## 10. Git

Commits are authored as `Rishabhtri18` (set in this repo's local git config). Push with
`git push -u origin feat/m3-req-to-pay`, then open a pull request to `main` on GitHub.
