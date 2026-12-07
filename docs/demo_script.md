# Demo script (5 minutes, deliverable 12)

**Before presenting (T-5 min):**

```bash
python manage.py seed_demo --reset   # wipes everything and rebuilds the Appendix A data, incl. the knowledge base
python manage.py ai_warmup           # load both models so the first answer is fast
```

Open four browser windows (private/incognito): Rohan (buyer), Suresh (Department head), Kavita (Finance
controller), Neeraj (Finance). Password for all: `Demo@1234`.

| Time | Presenter | Steps | Scenarios |
|---|---|---|---|
| 0:00-0:30 | M1 | Problem; architecture (Figure 1). Register: 14-character GSTIN -> inline error; PAN mismatch -> error; valid -> Pending company | 1, 2 |
| 0:30-1:45 | M2 | Rohan: VL-14 at 52,700 (Zenith's Anand sees 53,900). Cart 20 each of 4 items = 15,06,000 + GST; laptops to 50 -> 50,500. Buying assistant: 20-seat Pune; headsets under 3,000; "Order paper for the Pune office" | 4, 5, 13, 14, 15 |
| 1:45-3:15 | M3 | See the M3 steps below | 6, 7, 8, 11, 12 |
| 3:15-4:30 | M1 | Ask ProcureHub: INR 15 lakh approvers (v2026.2); letter of credit (not found, follow-up); Rohan vs Anand payment terms (Net 30 vs Net 45) | 16, 17, 18 |
| 4:30-5:00 | M2 | Stop Ollama: assistant shows the fallback, catalogue/cart/requisition still work. Close on the guardrails table and `pytest` | 19 |

## M3 steps (1:45-3:15)

1. **Budget block first (scenario 7).** Rohan: cart = 40 x VL-14 -> *Create requisition* -> fill the form -> red
   message "INR 21,08,000 exceeds the remaining budget of INR 18,50,000 for CC-PUN-IT." Nothing is saved.
   Set the cart back to 20 each of the four items.
2. **Create REQ-2026-0457 (scenario 6).** The right-hand card shows *remaining now 18,50,000, after 3,44,000* and
   the route *1 Department head (Suresh Menon), 2 Finance controller (Kavita Rao)*. Create the draft, then *Submit*:
   "Submitted. Waiting for step 1 of 2."
3. **Approvals (scenarios 8, 9).** Suresh: *Approvals* -> click *Reject* with an empty comment -> refused (reason
   required). Click *Approve*. Kavita: *Approve* -> "Approved. PO-MI-26-00795 issued."
4. **Goods receipt (scenario 11).** Rohan: *Purchase orders* -> PO-MI-26-00795 -> *Record goods receipt* -> 12
   chairs, everything else 0 -> "GRN-26-0220 recorded ... 8 unit(s) on backorder."
   (Or use the seeded PO-MI-26-00794, which already shows 8 chairs on backorder revised to 5 Dec.)
5. **Invoices (scenario 12).** Neeraj: tiles *Open 17,22,092 / Ready 15,41,552 / On hold 1,80,540 / Next due
   23 Dec 2026*. Open INV-26-7731 -> *Release* -> "Released for payment (sandbox)." Open INV-26-7742 -> *Release* ->
   refused: "DK-C1 unit price 7,650 vs PO 7,500 (+2.0%) > 1%".
6. Optional (scenario 10): Rohan, 4 x EL-T2 (26,400) -> submit -> auto-approved, PO issued without any approver.

Tip: show step 1 **before** approving REQ-2026-0457; afterwards CC-PUN-IT has only 3,44,000 left.
