# ProcureHub B2B Procurement Portal

HCLTech AI Commerce Hackathon, **Use Case 1**. A Django monolith with an AI buying assistant (AI-A) and a
grounded knowledge assistant (AI-B, RAG). All companies, people, prices and policies are synthetic.

> Work in progress: the full README (setup, demo accounts, folder map, known limitations) is finished at code freeze.

## Quick start (no Docker)

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # set DATABASE_URL=sqlite:///db.sqlite3 and LLM_PROVIDER=fake
python manage.py migrate
python manage.py runserver  # http://127.0.0.1:8000
pytest
```

## Quick start (Docker)

```bash
cp .env.example .env
docker compose up --build                  # web + db
docker compose --profile ai up --build     # also Ollama + model download
```

## Ownership

| Member | Owns |
| --- | --- |
| M1 | `config/`, Docker, `apps/core`, `apps/accounts`, `apps/knowledge` (AI-B), base templates, README |
| M2 | `apps/catalog`, `apps/ai_core` (LLM gateway), `apps/assistant` (AI-A) |
| M3 | `apps/procurement`, `apps/orders`, `apps/invoices`, `scripts/`, `docs/` |
