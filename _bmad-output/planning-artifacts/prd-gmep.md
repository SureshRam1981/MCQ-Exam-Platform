# GMEP — Product Requirements Document (PRD)

- Product: Generic MCQ Examination Platform (GMEP)
- Version: 1.0
- Phase: BMAD Phase 2 — Planning
- Status: Draft for product-owner approval
- Depends on: Phase 1 Product Brief and project decisions

## 1. Purpose

Define the functional and non-functional requirements for a local-first examination application that imports question papers from PDF, validates extracted content, conducts timed examinations, evaluates responses, and retains attempt history.

## 2. Product goals

1. Convert supported PDF question papers into structured examinations.
2. Preserve question wording, options, question type, correct answers and explanations.
3. Support single-select, multi-select and matrix/hotspot questions in the first release.
4. Provide a reliable timed examination experience with navigation and answer persistence.
5. Produce transparent results and per-question review after submission.
6. Enforce a maximum of ten attempts per published examination.
7. Persist transactional records in SQLite and complementary graph relationships in Neo4j.
8. Run locally on Windows and in Docker Desktop.

## 3. Users and operating context

### Primary user
A single local user who imports and takes examinations from PDF question banks.

### Operating assumptions
- Initial release is single-user and local.
- PDFs are supplied by the user and may contain selectable text, scanned pages, mixed layouts, diagrams or answer explanations.
- A PDF may not contain examination duration. Duration must be supplied through exam configuration.
- Extraction is not assumed to be correct. An administrator/user must inspect and approve a parsed examination before it becomes available to take.
- Neo4j is an additional graph store; SQLite is authoritative for exam state, answers, submissions and scores.

## 4. Scope

### In scope — MVP
- PDF upload/import from local file or browser upload.
- PDF metadata, page count and SHA-256 fingerprint.
- Text extraction with PyMuPDF and OCR fallback using Tesseract.
- Question, option, answer-key and explanation parsing.
- Parser validation and human review/edit before publication.
- Single-answer MCQ.
- Multi-answer MCQ with configured exact number of selections.
- Matrix/hotspot question representation for supported extracted layouts.
- Configurable duration per examination.
- Start, resume, answer, previous/next, question palette and progress status.
- Server-authoritative deadline and automatic submission at expiry.
- Maximum ten attempts per exam.
- Results: percentage, correct, incorrect, unanswered and per-question review.
- Attempt history.
- SQLite persistence and Neo4j graph projection.
- Structured logs, health endpoint and Docker Compose deployment.

### Out of scope — MVP
- Multi-user identity, roles and remote tenancy.
- Cloud hosting and public internet deployment.
- Payment, subscriptions and marketplace.
- Webcam proctoring or surveillance.
- AI-generated questions or AI grading.
- Native mobile applications.
- Adaptive testing and randomized exam assembly.
- External LMS integration.

## 5. Functional requirements

Priority: P0 = release blocker; P1 = important MVP capability; P2 = post-MVP.

### FR-001 — Import PDF [P0]
The system shall accept a PDF from a local path or browser upload.
Acceptance:
- Only PDF files are accepted.
- File size and page count limits are configurable.
- Invalid, encrypted, empty and unreadable PDFs produce actionable errors.
- Original file is retained in the configured data directory.
- A SHA-256 hash is stored to identify duplicate imports.
- User receives an import identifier and processing status.

### FR-002 — Extract text and page structure [P0]
The system shall extract text and page-level information using PyMuPDF.
Acceptance:
- Preserve page number and reading order where available.
- Record extraction method and warnings.
- OCR is attempted only for pages where text extraction is absent or below a configurable quality threshold.
- OCR availability and language configuration are checked.
- Original page references are retained for traceability.

### FR-003 — Parse questions and answer material [P0]
The system shall identify question boundaries, question text, options, question type, answer key and explanation where present.
Acceptance:
- Every parsed element records source page(s).
- Parser confidence and validation warnings are retained.
- Unknown or ambiguous structures are not silently converted into a guessed answer.
- Question numbering gaps and duplicates are flagged.
- A parser run is reproducible against a source-file hash and parser version.

### FR-004 — Review and publish parsed exam [P0]
The system shall provide a review workflow before an imported paper becomes playable.
Acceptance:
- User can inspect and edit question text, options, type, correct answer and explanation.
- User can mark a question as excluded.
- Invalid answer cardinality is blocked.
- Unresolved parser warnings are visible.
- Publication freezes an immutable exam revision.
- Published revision cannot be silently changed; edits create a new revision.

### FR-005 — Support single-select questions [P0]
A single-select question shall permit exactly one selected option.
Acceptance:
- UI uses radio controls.
- Server validates that the submitted option belongs to that question.
- Empty answer is allowed until submission.

### FR-006 — Support multi-select questions [P0]
A multi-select question shall specify its required selection count.
Acceptance:
- UI uses checkboxes.
- UI communicates the exact required count.
- Server rejects more than the permitted number of selections.
- Default scoring is exact-set match: all correct choices and no incorrect choices.
- Unanswered questions remain unanswered.

### FR-007 — Support matrix/hotspot questions [P1]
The system shall represent supported matrix questions as rows with selectable values/columns.
Acceptance:
- Each row has a stable identifier and allowed choices.
- The user can answer each row independently.
- Correct answers are stored per row.
- Scoring policy is defined per question and initially requires all rows correct.
- Unsupported image-coordinate hotspot questions are flagged for manual review and are not published as matrix questions by assumption.

### FR-008 — Configure examination [P0]
Each exam shall have a configurable duration and attempt limit.
Acceptance:
- Duration is stored in seconds.
- Maximum attempts defaults to 10 and cannot exceed 10 in MVP.
- Exam title, description and source file are retained.
- Missing duration blocks publication/start until configured.

### FR-009 — Start and resume attempt [P0]
The system shall create an attempt with a persisted start time and deadline.
Acceptance:
- Starting an attempt consumes one attempt slot.
- A user can resume an in-progress attempt after refresh/restart.
- Resume uses the original deadline; it never resets the timer.
- Only one in-progress attempt per exam is allowed in the single-user MVP.

### FR-010 — Save answers [P0]
The system shall persist answer changes.
Acceptance:
- Answers are saved through an API.
- Repeated saves are idempotent for the same question/answer state.
- UI indicates saving, saved or save failure.
- A failed save is not displayed as successfully saved.
- Server validates attempt status and deadline on every save.

### FR-011 — Navigate examination [P0]
The examination UI shall support previous/next and a question palette.
Acceptance:
- Palette shows current, answered and pending states.
- Selecting a palette item navigates directly to that question.
- Navigation does not erase saved answers.
- Question order is stable for an attempt.

### FR-012 — Enforce timer and auto-submit [P0]
The server shall be authoritative for exam deadline.
Acceptance:
- Deadline is persisted at attempt start.
- Client displays remaining time based on server time/deadline.
- Server rejects answer writes after expiry.
- Expiry triggers submission using answers already persisted.
- Refreshing or changing the browser clock does not extend the attempt.

### FR-013 — Submit and score [P0]
The system shall submit an attempt and calculate its result.
Acceptance:
- Submission is idempotent.
- Correct, incorrect and unanswered counts are calculated.
- Percentage denominator is the number of included questions in the published revision.
- Multi-select uses exact-set matching by default.
- Matrix scoring requires all rows correct in MVP.
- Result snapshot is persisted in SQLite.

### FR-014 — Review result [P0]
After submission, user can review each question.
Acceptance:
- Show question, user response, correct response, correctness and explanation.
- Correct answers are not exposed through pre-submission APIs or page source.
- Unanswered questions are explicitly identified.

### FR-015 — Attempt history [P1]
The system shall list attempts for an exam.
Acceptance:
- Show attempt number, start/submission time, status, score and duration.
- Maximum of ten attempts is enforced.
- In-progress, submitted and timed-out states are distinguishable.

### FR-016 — Persist graph relationships [P1]
The system shall project relevant records into Neo4j.
Acceptance:
- Nodes/relationships include Exam, ExamRevision, Question, Attempt, Response and UserProfile (local singleton).
- SQLite commit occurs before Neo4j projection.
- Neo4j outage does not lose a submitted result.
- Failed graph writes are logged and can be retried.
- Neo4j is not used as the transactional source of truth.

### FR-017 — Health and diagnostics [P1]
The system shall expose health/diagnostic status.
Acceptance:
- `/health` reports application health.
- Dependency checks distinguish SQLite and Neo4j status.
- Secrets are not returned in health output or logs.

## 6. Non-functional requirements

### NFR-001 Reliability
- A saved answer must survive browser refresh and application restart.
- Submission and scoring must be transactional in SQLite.
- Submission retries must not create duplicate results.

### NFR-002 Security and privacy
- Bind to localhost by default.
- Validate file type, size and path handling.
- Store uploads outside static/public directories.
- Never return answer keys before submission.
- Do not log answer keys, secrets or full sensitive file contents.
- Use environment variables for Neo4j credentials.
- Apply safe filename generation and prevent path traversal.

### NFR-003 Performance
Initial targets for local MVP:
- Typical question navigation response: under 500 ms on a supported local machine.
- Answer-save API: under 500 ms excluding unusual disk contention.
- Import processing time is measured and reported; no fixed SLA until representative PDFs are benchmarked.
- Large PDFs are processed without loading all page images into memory at once.

### NFR-004 Maintainability
- Modular monolith with separated API, domain services, PDF pipeline and repositories.
- Typed domain models and validated API schemas.
- Parser version and source hash retained.
- Unit, integration and end-to-end tests.

### NFR-005 Accessibility and usability
- Keyboard-operable controls.
- Labels associated with radio/checkbox controls.
- Clear answered/pending/current states that do not rely on color alone.
- Responsive layout for desktop and tablet browsers.

### NFR-006 Data integrity
- Foreign keys enabled in SQLite.
- Store timestamps in UTC.
- Use immutable published exam revisions.
- Use database transactions for answer and submission updates.
- Define backup/restore procedure before release.

## 7. Core business rules

1. A published exam revision is immutable.
2. Each attempt references exactly one published revision.
3. Starting an attempt consumes one of the ten attempt slots.
4. One active attempt per exam in the single-user MVP.
5. The server deadline is authoritative.
6. An attempt may be resumed only while status is `IN_PROGRESS` and deadline has not passed.
7. Expired attempts are submitted automatically.
8. Answer keys are hidden until the attempt is submitted.
9. SQLite is authoritative; Neo4j is an asynchronous/retryable projection.
10. Default multi-select scoring is exact-set matching.
11. Matrix question scoring requires all rows correct in MVP.
12. Unsupported question formats require manual review and may be excluded.

## 8. Attempt lifecycle

`NOT_STARTED → IN_PROGRESS → SUBMITTED`

Alternative terminal path:
`IN_PROGRESS → TIMED_OUT → SUBMITTED`

An attempt cannot return to `IN_PROGRESS` after submission. The result is immutable; corrections require a new exam revision and a new attempt.

## 9. Key data entities

- Exam
- ExamRevision
- SourceDocument
- ParserRun
- Question
- Option
- MatrixRow
- Attempt
- Response
- Result
- UserProfile

Detailed relational schema and graph mapping are in `database-model.md`.

## 10. API requirements

Base path: `/api/v1`

- `POST /exams/import`
- `GET /imports/{import_id}`
- `GET /exams`
- `GET /exams/{exam_id}`
- `GET /exams/{exam_id}/revisions/{revision_id}/review`
- `POST /exams/{exam_id}/revisions/{revision_id}/publish`
- `POST /exams/{exam_id}/attempts`
- `GET /attempts/{attempt_id}`
- `GET /attempts/{attempt_id}/questions/{question_number}`
- `PUT /attempts/{attempt_id}/responses/{question_id}`
- `GET /attempts/{attempt_id}/progress`
- `POST /attempts/{attempt_id}/submit`
- `GET /attempts/{attempt_id}/result`
- `GET /exams/{exam_id}/attempts`
- `GET /health`

API payload details are in `api-contracts.md`.

## 11. MVP release acceptance

MVP is accepted when:
- A representative PDF can be imported and parsed with source-page traceability.
- The user can correct parser mistakes and publish an exam revision.
- Single, multi-select and supported matrix questions render correctly.
- A timed attempt can be started, resumed and completed.
- Answers persist and question navigation accurately reflects progress.
- Timeout auto-submits and cannot be extended by browser refresh.
- Results and review are correct for all supported question types.
- Ten-attempt limit is enforced.
- SQLite retains all transactional records through restart.
- Neo4j outage does not block or lose submission.
- Automated tests pass and Docker Desktop startup is documented.

## 12. Open decisions requiring product-owner approval

- Maximum upload size and page count.
- Supported OCR languages.
- Whether negative marking is ever required (MVP default: no negative marking).
- Whether partially correct matrix scoring is needed (MVP default: all rows correct).
- Whether a user may delete an imported exam/attempt history (MVP default: no hard deletion through UI).
- Whether attempt limit should count started attempts (current default: yes).
- Exact parser confidence thresholds, to be calibrated using representative PDFs.
