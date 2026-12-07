# ProcureHub B2B Procurement Portal

HCLTech AI Commerce Hackathon, **Use Case 1: ProcureHub B2B Procurement Portal**.

A company registers, buyers raise requisitions against a budget, approvers follow the approval matrix, a purchase
order is issued, goods are received and supplier invoices are matched three ways before payment. Two AI modules sit
inside the product:

- **AI-A buying assistant**: a plain-language need becomes contract-catalogue recommendations, priced by code.
- **AI-B knowledge assistant (RAG)**: answers only from approved documents, with sources, version and confidence,
  and says so honestly when the documents do not cover a question.

All companies, people, prices, tax rates and policies are **synthetic** and invented for the exercise.

> **Backend language note (risk R1).** The event brief asks for a Java backend. This team's design uses a Python
> Django monolith. The tech lead (M1) confirms with the organisers at kick-off whether that is accepted, and records
> the answer here: _pending confirmation_.

## Stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.12 |
| Web framework | Django 5.2 LTS (templates + Bootstrap 5.3), session auth, CSRF |
| Database | PostgreSQL 17 (Docker) or SQLite (no-Docker fallback) |
| AI runtime | Ollama: `qwen2.5-coder` (chat, JSON schema output) and `nomic-embed-text` (embeddings) |
| Retrieval | numpy cosine similarity over chunk embeddings; BM25 (`rank-bm25`) fallback |
| Validation | `jsonschema` on every model output and every AI response |
| Serving | Gunicorn + WhiteNoise, Caddy for HTTPS (production) |
| Build / deps | pip + `requirements.txt` (pinned) |

## Prerequisites

- Docker Engine + Compose v2 **or** Python 3.12
- Optional: Ollama with `qwen2.5-coder:7b` (laptop) or `:3b` (Droplet) and `nomic-embed-text`
- No API keys are needed. All configuration comes from environment variables (`.env`, never committed).

## Run with Docker (recommended)

```bash
cp .env.example .env                      # set HOST_UID / HOST_GID to `id -u` / `id -g`
docker compose up --build                 # web + db; set LLM_PROVIDER=fake if you have no Ollama
docker compose --profile ai up --build    # also Ollama in Docker + model download (first time ~5 GB)
docker compose exec web python manage.py seed_demo --reset   # companies, users, catalogue, KB ...
open http://localhost:8000
```

`seed_demo --reset` wipes the database and loads every app's synthetic seed in dependency order (core, catalog,
procurement, orders, invoices, knowledge). The knowledge seed ingests `knowledge_base/` as its last step. To
re-ingest documents on their own: `python manage.py ingest_kb knowledge_base/ [--force]`.

## Run without Docker (fallback)

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# in .env: DATABASE_URL=sqlite:///db.sqlite3  and  LLM_PROVIDER=fake  (or a native Ollama URL)
python manage.py migrate
python manage.py seed_demo --reset
python manage.py runserver                # http://127.0.0.1:8000
```

## Tests

```bash
pytest                                     # unit + contract tests, fake LLM provider, no network
docker compose exec web pytest             # same inside Docker
pytest apps/knowledge -k injection         # one area
```

## Demo accounts (password `Demo@1234`)

| Login | Designation | Role | Approver type | Company / cost center |
| --- | --- | --- | --- | --- |
| rohan.mehta@meridian-ind.example | IT Procurement Executive, Pune | Buyer | - | Meridian, CC-PUN-IT (main demo buyer) |
| meera.pillai@meridian-ind.example | Operations Executive, Hyderabad | Buyer | - | Meridian, CC-HYD-OPS |
| suresh.menon@meridian-ind.example | Head of IT and Operations | Approver | Department head | Meridian (head of both cost centers) |
| kavita.rao@meridian-ind.example | Financial Controller | Approver | Finance controller | Meridian |
| lakshmi.iyer@meridian-ind.example | Chief Financial Officer | Approver | CFO | Meridian |
| vikram.shah@meridian-ind.example | Head of Procurement | Manager | Procurement manager | Meridian |
| neeraj.bhat@meridian-ind.example | Accounts Payable Officer | Finance | - | Meridian |
| admin@meridian-ind.example | Company Administrator | Company admin | - | Meridian |
| anand.kulkarni@zenith-tex.example | Administration Buyer, Surat | Buyer | - | Zenith Textiles (isolation tests) |

Every account has a profile menu (top right) and a **My profile** page at `/profile/`: designation, role,
approver type, company, cost centers with remaining budget and, for approvers, their bands in the approval matrix.

The demo date is frozen at **25 November 2026** (`PROCUREHUB_DEMO_DATE`) so the seed data behaves the same on
every run.

## Folder map

```
config/                 settings (env-driven; PROCUREHUB and AI dicts), root URLs, WSGI/ASGI      M1
apps/core/              tenant boundary, users, cost centers, audit log, numbering, money, clock,  M1
                        permissions, /healthz/, seed_demo
apps/accounts/          registration (GSTIN/PAN rules), email sign-in, role home, company admin    M1
apps/knowledge/         AI-B: ingest, retrieval, grounded answers, Ask page and API               M1
apps/catalog/           catalogue, contract and tier pricing, stock, cart                          M2
apps/ai_core/           LLM gateway shared by AI-A and AI-B (chat_json, embed, masking, logging)   M2
apps/assistant/         AI-A buying assistant                                                      M2
apps/procurement/       requisitions, budget check, approval route, approvals                      M3
apps/orders/            purchase orders, goods receipts                                            M3
apps/invoices/          three-way match                                                            M3
templates/, static/     Django templates per app; shared base.html, api.js
knowledge_base/         approved documents for AI-B (Markdown + front matter, PDF + .meta)
scripts/, docs/         AI evaluation harness and submission evidence                              M3
docker/, Dockerfile, compose*.yaml   containers for development and the DigitalOcean Droplet       M1
```

## Interfaces provided by M1

| ID | Function | Notes |
| --- | --- | --- |
| I-01 | `core.tenancy`: `Model.objects.for_org(org)`, `get_for_org_or_404(model, org, **lookup)` | another company's id is a 404 |
| I-02 | `core.permissions`: `@role_required(*roles)`, `@api_login_required`, `api_error(code, message, status, fields=None)`, `@active_company_required` | JSON for `/api/`, 403 page otherwise |
| I-03 | `core.money`: `money()`, `gst_for()`, `to_json_amount()`, `{{ v\|inr }}` | Decimal, ROUND_HALF_UP, `GST_RATE` from settings |
| I-04 | `core.numbering.next_number(key, fmt)`, `core.audit.audit(actor, org, event, obj, data=None)` | locked sequence; masked, append-only audit |
| I-05 | `core.clock.today()`, `core.clock.now()` | honours `PROCUREHUB_DEMO_DATE` |
| I-40 | `knowledge.answer.ask_question(user, question, *, history=(), filters=None) -> dict` | never raises; validated against `knowledge.schemas.KB_RESPONSE_SCHEMA` |

Services raise `core.errors.DomainError(code, message, fields=None, status=422)`. Seeds expose `seed(ctx)` in
`apps/<app>/seed.py`; `ctx.org['MI-00418']`, `ctx.user['rohan']`, `ctx.cost_center['CC-PUN-IT']` are filled by the
core seed.

## AI-B knowledge assistant: how it works

1. **Ingest** (`ingest_kb`): front matter (doc_key, title, doc_type, version, effective dates, organization,
   audience) from Markdown, or a `.meta` sidecar for PDFs; PDF text via pypdf. A document that names an unknown
   company is refused, and lines that address an AI ("ignore previous instructions", fake `<evidence>` tags) are
   stripped and the document is flagged.
2. **Chunk** by heading (900 characters, 120 overlap); the heading is the source section shown to users.
3. **Embed** with `nomic-embed-text` and store vectors with the chunk; unchanged files (same sha256) are skipped.
4. **Filter before scoring**: the user's company or all companies; audience contains the user's role or ALL (STAFF
   documents never reach a company user); in force on the demo date; latest version per document.
5. **Retrieve** top 5 by cosine similarity, or BM25 when embeddings are unavailable or were made by another model.
6. **Threshold**: best score below 0.65 (BM25: keyword coverage below 0.5) returns an honest not-found response
   **without calling the model**, with an offer to send the question to the account manager.
7. **Answer** with the evidence inside `<evidence>` tags declared as data; the model must return JSON matching
   `ANSWER_SCHEMA`, whose `citedChunks` may only name the evidence ids shown.
8. **Confidence in code**: HIGH when the best cited chunk scores at least 0.80 (vector mode), otherwise MEDIUM with
   a follow-up offer. Answers containing numbers that appear in neither the cited evidence nor the question are
   discarded.
9. **Fallback**: if the model is down, slow or returns invalid output, the user sees the top passages verbatim
   (LOW, follow-up offered, `meta.fallback = true`). The core journey is unaffected.

Settings live in `.env`: `RAG_TOP_K`, `RAG_HIGH_THRESHOLD`, `RAG_MIN_THRESHOLD`, `RAG_BM25_MIN_COVERAGE`,
`LLM_TIMEOUT_SECONDS`. The fake provider (`LLM_PROVIDER=fake`) always uses BM25 because hashing embeddings carry no
meaning.

## Security notes (M1 areas)

- Company isolation: `for_org()` / `get_for_org_or_404()` on every tenant query; AI-B filters documents by company
  before scoring.
- Passwords: Argon2 hashes, strong-password validator, one generic sign-in error, 8-hour sessions that end when the
  browser closes; failed sign-ins are audited with the email masked.
- CSRF on every POST (JSON calls send `X-CSRFToken` from `static/js/api.js`); no CSRF-exempt views.
- Secrets only in `.env` (git-ignored); production compose refuses to start without `POSTGRES_PASSWORD` and
  `SITE_ADDRESS`. Secure cookies are on whenever `DEBUG` is off (`DJANGO_SECURE_COOKIES=0` only for the plain-HTTP
  fallback).

## Deployment (DigitalOcean Droplet)

```bash
git clone <repo> /opt/procurehub && cd /opt/procurehub
cp .env.example .env    # DJANGO_DEBUG=0, long DJANGO_SECRET_KEY, POSTGRES_PASSWORD, SITE_ADDRESS=<ip-with-dashes>.sslip.io,
                        # DJANGO_ALLOWED_HOSTS, DJANGO_CSRF_TRUSTED_ORIGINS=https://..., OLLAMA_CHAT_MODEL=qwen2.5-coder:3b
docker compose -f compose.production.yaml up -d --build
docker compose -f compose.production.yaml exec web python manage.py seed_demo --reset
curl -fsS https://<ip-with-dashes>.sslip.io/healthz/
```

Only Caddy publishes ports (80/443); Postgres and Ollama stay internal. `/healthz/` reports `ok`, `degraded` (AI
down, app still healthy) or 503 (database down).

## Known limitations

- Payments, GSTIN verification, OTP and the account-manager follow-up are simulated.
- The company admin can add and deactivate users; changing an existing user's role is done in the Django admin.
- AI-B keeps only the last two questions as conversation context, in the session.
- BM25 fallback matching is keyword-based (with light stemming), so paraphrased questions match less well than with
  embeddings.
