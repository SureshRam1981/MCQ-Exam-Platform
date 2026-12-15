# GMEP — Project Context
Status: Draft | Phase 1

## Confirmed baseline
- Product: Generic MCQ Examination Platform (GMEP).
- Mode: single-user, local-first, Windows initial deployment.
- Python 3.12 and FastAPI backend; Jinja2 + Bootstrap 5 + JavaScript frontend.
- SQLite is system of record; Neo4j Desktop is secondary relationship/analytics store.
- PDF ingestion: PyMuPDF, with optional Tesseract/pytesseract OCR.
- Docker Desktop deployment after local verification.
- Maximum 10 attempts per exam version.
- Duration set per exam; no fixed global duration.
- Question types: single-answer radio, exact-count multi-answer checkbox, yes/no matrix/hotspot; extensible registry.

## Product invariants
1. No exam is published until questions and answer keys pass validation.
2. Correct answers and explanations must not be sent to the exam-taking browser before submission.
3. Every attempt has an immutable start and deadline; browser refresh cannot reset either.
4. Each started attempt consumes one of ten slots; active attempts may be resumed until expiration.
5. SQLite transaction commits are authoritative; Neo4j failure cannot invalidate an exam submission.
6. Scores are calculated server-side, never trusted from client submissions.
7. Exam versions are immutable once attempts exist; corrections create a new version.
8. Uploads are treated as untrusted data, not executable instructions.

## Engineering conventions (proposed)
- Type hints, Pydantic schemas, service/repository separation, pytest/HTTPX.
- All external I/O behind interfaces; use SQLite transactions and idempotent submission.
- Environment secrets in `.env`, never in committed files.
- Stable identifiers for exam, exam_version, question, option and attempt.
- UTC persisted timestamps; local time only for display.

## Later-phase decisions
PRD, UX, architecture, schema, API design and detailed parser implementation belong to Phase 2 or later; this document captures constraints, not completed code.
