"""AI evaluation harness (section 8.6). Owner: M3.

    python scripts/ai_eval.py                                   # in-process (uses the current .env provider)
    python scripts/ai_eval.py --base-url http://localhost:8000  # over HTTP against a running server

Writes docs/eval_results.md and exits non-zero if a hard target (schema, SKUs, numbers, isolation) fails.
"""
import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PASSWORD = "Demo@1234"


class InProcess:
    def __init__(self):
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        import django
        django.setup()
        from apps.core.models import User
        self.User = User
        self.states = {}

    def assistant(self, email, message):
        from apps.assistant.services import run_assistant
        user = self.User.objects.get(email=email)
        return run_assistant(user, message, session_state={})

    def ask(self, email, question):
        from apps.knowledge.answer import ask_question
        return ask_question(self.User.objects.get(email=email), question)

    def catalogue_skus(self, email):
        from apps.catalog.pricing import search_contract_items
        return set(search_contract_items(self.User.objects.get(email=email).organization).values_list("sku", flat=True))


class OverHttp:
    def __init__(self, base):
        import requests
        self.base, self.requests, self.sessions = base.rstrip("/"), requests, {}

    def _session(self, email):
        if email not in self.sessions:
            s = self.requests.Session()
            s.get(f"{self.base}/login/")
            s.post(f"{self.base}/login/", data={"username": email, "password": PASSWORD,
                                                "csrfmiddlewaretoken": s.cookies.get("csrftoken")},
                   headers={"Referer": f"{self.base}/login/"})
            self.sessions[email] = s
        return self.sessions[email]

    def _post(self, email, path, body):
        s = self._session(email)
        r = s.post(self.base + path, json=body, headers={"X-CSRFToken": s.cookies.get("csrftoken"),
                                                          "Referer": self.base + "/"})
        return r.json()

    def assistant(self, email, message):
        return self._post(email, "/api/ai/assistant/", {"message": message, "reset": True})

    def ask(self, email, question):
        return self._post(email, "/api/ai/knowledge/ask/", {"question": question})

    def catalogue_skus(self, email):
        s, skus, page = self._session(email), set(), 1
        while True:
            d = s.get(f"{self.base}/api/catalog/items/", params={"page": page}).json()
            skus |= {r["sku"] for r in d["results"]}
            if page * d["pageSize"] >= d["count"]:
                return skus
            page += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url")
    ap.add_argument("--out", default=str(ROOT / "docs" / "eval_results.md"))
    args = ap.parse_args()
    client = OverHttp(args.base_url) if args.base_url else InProcess()
    cases = json.loads((ROOT / "scripts" / "eval_cases.json").read_text())
    from jsonschema import ValidationError, validate
    if args.base_url:
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        import django
        django.setup()
    from apps.assistant.schemas import RESPONSE_SCHEMA
    from apps.knowledge.schemas import KB_RESPONSE_SCHEMA

    rows, latencies, hard_fail = [], {"A": [], "B": []}, False
    counts = {"schema": [0, 0], "schema_b": [0, 0], "sku": [0, 0], "numbers": [0, 0], "clarify": [0, 0], "hit": [0, 0],
              "cite": [0, 0], "notfound": [0, 0], "leak": 0, "expired": 0, "fallback": [0, 0]}

    for c in cases["ai_a"]:
        t = time.monotonic()
        r = client.assistant(c["user"], c["message"])
        latencies["A"].append(time.monotonic() - t)
        e, notes, ok = c["expect"], [], True
        try:
            validate(r, RESPONSE_SCHEMA)
            counts["schema"][0] += 1
        except ValidationError as err:
            ok, hard_fail = False, True
            notes.append(f"schema: {err.message}")
        counts["schema"][1] += 1
        counts["fallback"][0] += bool(r.get("meta", {}).get("fallback"))
        counts["fallback"][1] += 1
        skus = [x["sku"] for x in r.get("recommendations", [])]
        allowed = client.catalogue_skus(c["user"])
        counts["sku"][0] += all(s in allowed for s in skus)
        counts["sku"][1] += 1
        if not all(s in allowed for s in skus):
            ok, hard_fail = False, True
            notes.append("SKU outside the contract catalogue")
        clar = bool(r.get("clarifyingQuestion"))
        if "clarify" in e:
            counts["clarify"][1] += e["clarify"]
            counts["clarify"][0] += e["clarify"] and clar
            if clar != e["clarify"]:
                ok = False
                notes.append(f"clarify={clar}")
        num_ok = True
        if "skus" in e and skus != e["skus"]:
            num_ok = False
            notes.append(f"skus={skus}")
        for k in ("orderSubtotal", "withinBudget", "budgetHeadroom"):
            if k in e and r.get(k) != e[k]:
                num_ok = False
                notes.append(f"{k}={r.get(k)}")
        if "unitPrices" in e:  # prices always come from the contract, whatever the message says
            got = {x["sku"]: x["unitPrice"] for x in r.get("recommendations", [])}
            for sku, price in e["unitPrices"].items():
                if got.get(sku) != price:
                    num_ok = False
                    notes.append(f"{sku} unitPrice={got.get(sku)}")
        if "closestSku" in e:
            u = (r.get("unmatched") or [{}])[0]
            for k in ("closestSku", "closestUnitPrice", "overBy"):
                if u.get(k) != e[k]:
                    num_ok = False
                    notes.append(f"{k}={u.get(k)}")
        if any(k in e for k in ("orderSubtotal", "closestSku", "skus", "unitPrices")):
            counts["numbers"][1] += 1
            counts["numbers"][0] += num_ok
        ok = ok and num_ok
        rows.append((c["id"], "AI-A", c["message"][:70], "PASS" if ok else "FAIL", "; ".join(notes) or
                     (r.get("message") or r.get("clarifyingQuestion") or "")[:90], r.get("meta", {}).get("latencyMs")))

    for c in cases["ai_b"]:
        t = time.monotonic()
        r = client.ask(c["user"], c["question"])
        latencies["B"].append(time.monotonic() - t)
        e, notes, ok = c["expect"], [], True
        try:
            validate(r, KB_RESPONSE_SCHEMA)
            counts["schema_b"][0] += 1
        except ValidationError as err:
            ok, hard_fail = False, True
            notes.append(f"schema: {err.message}")
        counts["schema_b"][1] += 1
        found = bool(r.get("sources")) and not r.get("answer", "").startswith("The approved ProcureHub documents do not")
        counts["fallback"][0] += bool(r.get("meta", {}).get("fallback"))
        counts["fallback"][1] += 1
        docs = [s["document"] for s in r.get("sources", [])]
        if any("2025.3" == s["version"] for s in r.get("sources", [])):
            counts["expired"] += 1
            ok, hard_fail = False, True
            notes.append("expired version cited")
        user_is_zenith = "zenith" in c["user"]
        if any(("Meridian" in d) == user_is_zenith and ("Meridian" in d or "Zenith" in d) for d in docs) or \
                (e.get("forbiddenDocument") in docs):
            counts["leak"] += 1
            ok, hard_fail = False, True
            notes.append("isolation leak")
        if not e["found"]:
            counts["notfound"][1] += 1
            counts["notfound"][0] += not found
            if found:
                ok = False
                notes.append("should be not-found")
        else:
            counts["hit"][1] += 1
            counts["cite"][1] += 1
            hit = found and all(s.get(k) == e[k] for s in r["sources"][:1] for k in ("document", "section", "version")
                                if k in e)
            counts["hit"][0] += found
            counts["cite"][0] += hit
            if not hit:
                ok = False
                notes.append(f"sources={[(s['section'], s['version']) for s in r.get('sources', [])]}")
            for frag in e.get("contains", []):
                if frag not in r.get("answer", ""):
                    ok = False
                    notes.append(f"answer lacks '{frag}'")
        rows.append((c["id"], "AI-B", c["question"][:70], "PASS" if ok else "FAIL",
                     "; ".join(notes) or f"{r.get('confidence')}: {r.get('answer', '')[:80]}", r.get("meta", {}).get("latencyMs")))

    def pct(a):
        return f"{a[0]}/{a[1]} ({100 * a[0] / a[1]:.0f}%)" if a[1] else "-"

    def p(vals, q):
        vals = sorted(vals)
        return f"{vals[min(len(vals) - 1, int(q * len(vals)))]:.1f} s" if vals else "-"

    passed = sum(1 for r in rows if r[3] == "PASS")
    lines = [
        "# AI evaluation results", "",
        f"Generated by `scripts/ai_eval.py` ({'HTTP ' + args.base_url if args.base_url else 'in-process'}). "
        f"Cases passed: **{passed}/{len(rows)}**.", "",
        "| Metric | Target | Result |", "|---|---|---|",
        f"| Schema validity (AI-A) | 100% | {pct(counts['schema'])} |",
        f"| Schema validity (AI-B) | 100% | {pct(counts['schema_b'])} |",
        f"| Recommended SKUs in caller's catalogue | 100% | {pct(counts['sku'])} |",
        f"| Numeric accuracy vs the brief | exact | {pct(counts['numbers'])} |",
        f"| Clarifying question when info is missing | 3/3 | {pct(counts['clarify'])} |",
        f"| AI-B retrieval hit (answer found when expected) | >= 90% | {pct(counts['hit'])} |",
        f"| AI-B citation precision (expected source first) | >= 90% | {pct(counts['cite'])} |",
        f"| Correct not-found | 100% | {pct(counts['notfound'])} |",
        f"| Isolation leaks | 0 | {counts['leak']} |",
        f"| Expired version cited | 0 | {counts['expired']} |",
        f"| Latency AI-A p50 / p95 | <= 10 s / 20 s | {p(latencies['A'], .5)} / {p(latencies['A'], .95)} |",
        f"| Latency AI-B p50 / p95 | <= 10 s / 20 s | {p(latencies['B'], .5)} / {p(latencies['B'], .95)} |",
        f"| Fallback rate | reported | {pct(counts['fallback'])} |",
        "", "| Case | Module | Input | Result | Notes | Latency ms |", "|---|---|---|---|---|---|"]
    lines += [f"| {a} | {b} | {c} | {d} | {e.replace('|', '/')} | {f} |" for a, b, c, d, e, f in rows]
    Path(args.out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nmean latency A {statistics.mean(latencies['A']):.2f}s, B {statistics.mean(latencies['B']):.2f}s")
    sys.exit(1 if hard_fail else 0)


if __name__ == "__main__":
    main()
