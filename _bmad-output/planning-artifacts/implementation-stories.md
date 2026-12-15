# GMEP — Epics and Implementation Stories

- Version: 1.0
- Status: Proposed backlog
- Delivery: story-by-story; each story must meet its acceptance criteria and tests.

## Epic 1 — Project foundation

### GMEP-001 Create Python application skeleton [P0]
As a developer, I want a modular FastAPI project so that features have clear boundaries.
Acceptance:
- Python 3.12 project and virtual environment documented.
- FastAPI app starts locally.
- `/health` returns 200.
- Configuration is environment-driven and validated.
- Pytest baseline passes.

### GMEP-002 Establish quality gates [P0]
- Ruff/format or equivalent configured.
- Pytest and HTTPX configured.
- CI-ready test command documented.
- `.env` and private data excluded from Git.

## Epic 2 — Persistence foundation

### GMEP-003 Create SQLite schema and migrations [P0]
- Tables from database model created through migrations.
- Foreign keys enabled.
- Unique constraints and indexes tested.
- UTC timestamp convention documented.

### GMEP-004 Add Neo4j connectivity and repository [P1]
- Connection settings read from environment.
- Connectivity verification available.
- MERGE-based repository operations are idempotent.
- Neo4j outage does not break SQLite operations.

### GMEP-005 Implement durable graph outbox [P1]
- SQLite outbox records projection events.
- Worker retries failed projections.
- Retry count and last error recorded.
- Duplicate delivery does not duplicate graph nodes/relationships.

## Epic 3 — PDF import and parsing

### GMEP-006 Secure PDF upload and storage [P0]
- Accept PDF only.
- Enforce configured size/page limits.
- Store under generated filename outside static directory.
- Hash and metadata persisted.
- Reject invalid/encrypted/unreadable input with actionable error.

### GMEP-007 Extract text and page metadata [P0]
- PyMuPDF extracts page text.
- Page numbers retained.
- Empty/low-text pages flagged for OCR.
- Unit tests use text-based and scanned fixtures.

### GMEP-008 Add OCR fallback [P1]
- Tesseract availability checked.
- OCR only selected pages.
- OCR language configurable.
- OCR output records source page and extraction method.

### GMEP-009 Parse question structures [P0]
- Identify question boundaries, options and numbering.
- Identify single-select and multi-select patterns.
- Capture answer key and explanation where available.
- Preserve source-page references.
- Unknown structures become warnings, not fabricated data.

### GMEP-010 Parse matrix/hotspot structures [P1]
- Represent supported row/column matrix forms.
- Validate each row's answer.
- Image-coordinate hotspot formats remain unsupported until a dedicated design is approved.

### GMEP-011 Build parser review workflow [P0]
- Display all parsed questions and warnings.
- Edit question, options, type, answer and explanation.
- Exclude unsupported/ambiguous questions.
- Block publication for invalid required fields.

## Epic 4 — Exam lifecycle

### GMEP-012 Create exam revisions and publication [P0]
- Configure title, duration and attempt limit.
- Validate all included questions.
- Publish immutable revision.
- Changes after publication create a new revision.

### GMEP-013 Implement single-select response [P0]
- Radio UI and API.
- Validate option belongs to question.
- Save response transactionally.

### GMEP-014 Implement multi-select response [P0]
- Checkbox UI and API.
- Enforce exact selection cardinality.
- Exact-set scoring tests.

### GMEP-015 Implement matrix response [P1]
- Row-level UI and API.
- Validate row and choice IDs.
- All-rows-correct scoring tests.

## Epic 5 — Timed exam experience

### GMEP-016 Start and resume attempts [P0]
- Create persisted start/deadline.
- Enforce ten-attempt maximum.
- Resume existing active attempt.
- Prevent concurrent active attempts for same exam.

### GMEP-017 Implement authoritative timer [P0]
- Timer based on server deadline.
- Refresh does not reset timer.
- Writes rejected after expiry.
- Expiry triggers automatic submission.

### GMEP-018 Build exam navigation UI [P0]
- Previous/next.
- Question palette.
- Current/answered/pending states.
- Direct question navigation.
- Responsive behavior.

### GMEP-019 Implement reliable autosave [P0]
- Save status visible.
- Retry failed writes safely.
- Reload restores persisted answers.
- No false “saved” state.

## Epic 6 — Submission, scoring and history

### GMEP-020 Implement transactional submission [P0]
- Submission idempotent.
- Deadline and status checked.
- Score and result snapshot committed atomically.
- Correct/wrong/unanswered totals reconcile.

### GMEP-021 Build result and review UI [P0]
- Summary metrics.
- User response vs correct answer.
- Explanation.
- No answer key before submission.

### GMEP-022 Build attempt history [P1]
- Show attempt number/status/time/score.
- Enforce ten attempts.
- Resume valid in-progress attempt.

## Epic 7 — Deployment and readiness

### GMEP-023 Add structured logging and health checks [P1]
- Correlation IDs.
- JSON logs.
- SQLite/Neo4j dependency status.
- No secrets or answer keys in logs.

### GMEP-024 Docker Desktop deployment [P0]
- Dockerfile and Compose configuration.
- Persistent data volume.
- Environment example.
- Health check and startup instructions.
- Document host-to-Neo4j connectivity.

### GMEP-025 End-to-end acceptance suite [P0]
- Import representative PDF.
- Review/publish.
- Take exam containing each supported type.
- Test refresh, timeout, submit, scoring, history and Neo4j outage.
- Record test evidence.

## Suggested implementation order

1. GMEP-001 to 005 (foundation and persistence)
2. GMEP-006 to 011 (PDF pipeline and review)
3. GMEP-012 to 015 (exam revision and question types)
4. GMEP-016 to 019 (attempt and UI)
5. GMEP-020 to 022 (results/history)
6. GMEP-023 to 025 (observability, Docker, acceptance)

Do not begin all epics in parallel. Complete vertical slices and keep the main branch runnable.
