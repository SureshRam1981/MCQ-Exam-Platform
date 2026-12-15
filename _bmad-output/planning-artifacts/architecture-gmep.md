# GMEP — System Architecture

- Version: 1.0
- Style: Modular monolith
- Status: Proposed MVP architecture

## 1. Architecture decision

Use a modular monolith rather than microservices. The initial deployment is a single-user local application. Clear module boundaries allow later extraction if scale or deployment requirements justify it.

## 2. Logical architecture

```mermaid
flowchart TB
    U[User / Browser] --> UI[Jinja2 + Bootstrap + JavaScript]
    UI --> API[FastAPI REST API]
    API --> AUTH[Local access boundary / request validation]
    API --> EXAM[Exam & Attempt Services]
    API --> IMP[PDF Import Pipeline]
    IMP --> EXT[PyMuPDF Text Extraction]
    EXT --> OCR[Tesseract OCR Fallback]
    EXT --> PARSE[Question / Answer Parser]
    OCR --> PARSE
    PARSE --> REVIEW[Parser Validation & Human Review]
    REVIEW --> EXAM
    EXAM --> SCORE[Scoring & Result Service]
    EXAM --> SQL[(SQLite — system of record)]
    IMP --> FILES[(Private Upload Storage)]
    SCORE --> SQL
    SQL --> OUTBOX[Graph Projection Retry Queue]
    OUTBOX --> NEO[(Neo4j Desktop)]
    API --> OBS[Structured Logs / Metrics / Health]
```

## 3. Runtime components

### Presentation
- Jinja2 server-rendered pages.
- Bootstrap 5 responsive layout.
- Small JavaScript modules for timer, answer saves, navigation and progress.

### API
- FastAPI routers grouped by imports, exams, attempts and results.
- Pydantic request/response schemas.
- Central exception handling and request correlation ID.

### Domain services
- `ImportService`: stores and fingerprints PDF.
- `ExtractionService`: text and page extraction.
- `OCRService`: OCR fallback.
- `QuestionParser`: converts extracted content to draft question structures.
- `ValidationService`: structural and semantic validation.
- `ExamService`: revisions, configuration and publication.
- `AttemptService`: start/resume/deadline/status.
- `ResponseService`: answer validation and persistence.
- `ScoringService`: deterministic scoring.
- `ResultService`: immutable result snapshot.
- `GraphProjectionService`: Neo4j synchronization.

### Persistence
- SQLite: authoritative transactional data.
- Neo4j: graph relationships and queryable history.
- Private filesystem: original PDFs and optional page artifacts.

## 4. PDF processing pipeline

1. Receive PDF and validate extension, MIME signature, size and readability.
2. Store using generated UUID filename; never trust supplied path/name.
3. Compute SHA-256 and create SourceDocument record.
4. Extract text page-by-page with PyMuPDF.
5. Assess page extraction quality.
6. OCR only pages below threshold when OCR is configured.
7. Parse question boundaries, options, question type, answer key and explanation.
8. Attach source page references and parser version.
9. Run structural validation and confidence checks.
10. Present draft for human review.
11. Publish immutable ExamRevision only after validation.

Parser must not invent missing options, correct answers, explanations or hotspot semantics.

## 5. Reliability and transaction strategy

- SQLite transaction is the commit boundary for answer saves and submissions.
- Submission computes score and persists response/result snapshot in one transaction.
- Neo4j writes occur after SQLite commit.
- Store failed graph projection work in a durable outbox table; retry independently.
- Neo4j unavailable: core examination remains usable.
- Use SQLite foreign keys, WAL mode where appropriate, busy timeout and controlled connection lifecycle.

## 6. Security boundaries

- Localhost bind by default.
- Upload directory is not web-served.
- Generated storage names and strict path resolution.
- File size/page count limits.
- Answer-key fields excluded from active-attempt schemas.
- Validate attempt ownership against the local singleton user context.
- Environment-based Neo4j credentials; `.env` excluded from version control.
- No secrets or answer keys in logs.

## 7. Observability

- JSON structured logs.
- Request/correlation ID.
- Import duration, page count, OCR pages, parser warnings and parse outcome.
- Answer-save failures and submission failures.
- SQLite and Neo4j health status.
- Metrics may include request count/duration, import processing duration, parser failure count and graph projection backlog.

## 8. Deployment topology

### Local Windows
- Python 3.12 virtual environment.
- FastAPI/Uvicorn.
- SQLite database under private `data/`.
- Neo4j Desktop Bolt endpoint supplied by environment configuration.

### Docker Desktop
- Application container.
- Persistent volume for SQLite and uploaded PDFs.
- Neo4j may remain on host Desktop database or be containerized later.
- If connecting to host Neo4j from container, configure host gateway appropriately; do not assume `localhost` inside container points to Windows host.
- Health checks and restart policy.
- Back up persistent volumes.

## 9. Proposed source layout

```text
app/
  main.py
  api/
    import_routes.py
    exam_routes.py
    attempt_routes.py
    result_routes.py
    health_routes.py
  core/
    config.py
    logging.py
    exceptions.py
    observability.py
  pdf/
    storage.py
    extractor.py
    ocr_service.py
    question_parser.py
    answer_parser.py
    validator.py
  exam/
    exam_service.py
    revision_service.py
    attempt_service.py
    response_service.py
    timer_service.py
    scoring_service.py
    result_service.py
  models/
    domain.py
    schemas.py
  repositories/
    sqlite/
    neo4j/
  templates/
  static/
tests/
  unit/
  integration/
  e2e/
```

## 10. Architecture decisions (ADRs)

- ADR-001: Modular monolith for MVP.
- ADR-002: SQLite is system of record; Neo4j is projection/analytics store.
- ADR-003: Published exam revisions are immutable.
- ADR-004: Server-authoritative timer and deadline.
- ADR-005: Human validation before exam publication.
- ADR-006: Exact-set multi-select scoring by default.
- ADR-007: Attempt slot consumed when attempt starts.
- ADR-008: Durable outbox for Neo4j projection retry.
