# GMEP – Generic MCQ Examination Platform

Copyright © 2026 Superimpose Technology Private Limited. All rights reserved.

Upload a PDF of multiple-choice questions, review and publish it as an exam, and let candidates
take it – timed, auto-saved and scored. Built to run as **multiple identical instances** behind a
load balancer.

## Two interfaces

| Portal | URL | Who | What |
|---|---|---|---|
| **Admin** | `/admin/` | Administrators | Upload PDFs, review/edit parsed questions, publish exams, manage users |
| **Exam** | `/exam/` | Candidates (admins too) | Sign in, start/resume timed exams, see results and history |

`/` redirects to the exam portal. The API lives under `/api/v1` (interactive docs at `/docs` outside
production).

## Quick start (development, single process, SQLite)

```powershell
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"          # add ,ocr for hotspot/matrix image OCR
alembic upgrade head
$env:GMEP_BOOTSTRAP_ADMIN_EMAIL="admin@example.com"
$env:GMEP_BOOTSTRAP_ADMIN_PASSWORD="a-long-password"
uvicorn app.main:app --reload     # .env sets GMEP_INLINE_JOBS=true so no worker is needed
```
Open http://127.0.0.1:8000/admin/ and sign in.

## Production (multi-instance)

```bash
cp .env.production.example .env.production      # set secrets
docker compose --env-file .env.production up -d --build --scale web=3 --scale worker=2
```
PostgreSQL + one-shot migrations + 3 web instances + 2 workers + nginx on port 8080.
See **docs/DEPLOYMENT.md**; day-2 tasks in **docs/OPERATIONS.md**.

## Documentation

| Document | Audience |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Engineers – how multi-instance works |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | DevOps – install, configure, scale, upgrade |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | On-call – monitoring, backup, runbook |
| [docs/SECURITY.md](docs/SECURITY.md) | Security/compliance |
| [docs/API.md](docs/API.md) | Integrators |
| [docs/ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) | Administrators |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Candidates |
| [CHANGELOG.md](CHANGELOG.md) | Everyone |
| Planning artefacts | `_bmad-output/planning-artifacts/` |

## Tests
```powershell
pytest -q                                              # SQLite
$env:GMEP_TEST_DATABASE_URL="postgresql+psycopg://user:pw@localhost/gmep_test"; pytest -q   # PostgreSQL
```

## Licence
Proprietary – see [LICENSE](LICENSE). Superimpose Technology Private Limited.
