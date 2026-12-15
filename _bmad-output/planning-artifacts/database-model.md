# GMEP — Database Model

- Version: 1.0
- Primary store: SQLite
- Graph store: Neo4j Desktop
- Status: Proposed logical and relational model

## 1. Design rules

- SQLite is authoritative for all transactional exam data.
- Neo4j is a rebuildable graph projection, not the only copy of any result.
- Use UUID/ULID-style string identifiers.
- Store timestamps in UTC ISO-8601.
- Enable SQLite foreign keys.
- Published exam revisions and submitted results are immutable.
- Never store correct answers in attempt response payloads returned before submission.

## 2. Relational entities

### user_profiles
- `id` TEXT PK
- `display_name` TEXT
- `created_at` TEXT NOT NULL
MVP contains one local profile; this does not imply multi-user authentication.

### source_documents
- `id` TEXT PK
- `original_filename` TEXT
- `stored_path` TEXT NOT NULL
- `sha256` TEXT NOT NULL
- `file_size_bytes` INTEGER NOT NULL
- `page_count` INTEGER
- `status` TEXT NOT NULL (`RECEIVED`, `PROCESSING`, `PARSED`, `FAILED`)
- `created_at` TEXT NOT NULL

### parser_runs
- `id` TEXT PK
- `source_document_id` TEXT FK
- `parser_version` TEXT NOT NULL
- `started_at`, `completed_at` TEXT
- `status` TEXT NOT NULL
- `warnings_json` TEXT
- `statistics_json` TEXT

### exams
- `id` TEXT PK
- `title` TEXT NOT NULL
- `description` TEXT
- `created_at` TEXT NOT NULL
- `archived_at` TEXT NULL

### exam_revisions
- `id` TEXT PK
- `exam_id` TEXT FK NOT NULL
- `source_document_id` TEXT FK
- `revision_number` INTEGER NOT NULL
- `duration_seconds` INTEGER NOT NULL
- `max_attempts` INTEGER NOT NULL DEFAULT 10
- `status` TEXT NOT NULL (`DRAFT`, `PUBLISHED`, `ARCHIVED`)
- `content_hash` TEXT
- `published_at` TEXT NULL
- UNIQUE (`exam_id`, `revision_number`)

### questions
- `id` TEXT PK
- `exam_revision_id` TEXT FK NOT NULL
- `question_number` INTEGER NOT NULL
- `question_type` TEXT NOT NULL (`SINGLE_SELECT`, `MULTI_SELECT`, `MATRIX`)
- `prompt` TEXT NOT NULL
- `explanation` TEXT NULL
- `source_pages_json` TEXT
- `parser_confidence` REAL
- `required_selections` INTEGER NULL
- `scoring_policy` TEXT NOT NULL
- `is_included` INTEGER NOT NULL DEFAULT 1
- UNIQUE (`exam_revision_id`, `question_number`)

### question_options
- `id` TEXT PK
- `question_id` TEXT FK NOT NULL
- `option_key` TEXT NOT NULL
- `option_text` TEXT NOT NULL
- `is_correct` INTEGER NOT NULL
- `display_order` INTEGER NOT NULL
- UNIQUE (`question_id`, `option_key`)

### matrix_rows
- `id` TEXT PK
- `question_id` TEXT FK NOT NULL
- `row_key` TEXT NOT NULL
- `row_label` TEXT NOT NULL
- `display_order` INTEGER NOT NULL
- UNIQUE (`question_id`, `row_key`)

### matrix_cells
- `id` TEXT PK
- `matrix_row_id` TEXT FK NOT NULL
- `choice_key` TEXT NOT NULL
- `choice_label` TEXT NOT NULL
- `is_correct` INTEGER NOT NULL
- UNIQUE (`matrix_row_id`, `choice_key`)

### attempts
- `id` TEXT PK
- `exam_id` TEXT FK NOT NULL
- `exam_revision_id` TEXT FK NOT NULL
- `user_profile_id` TEXT FK NOT NULL
- `attempt_number` INTEGER NOT NULL
- `status` TEXT NOT NULL (`IN_PROGRESS`, `SUBMITTED`, `TIMED_OUT`)
- `started_at` TEXT NOT NULL
- `deadline_at` TEXT NOT NULL
- `submitted_at` TEXT NULL
- `UNIQUE (exam_revision_id, user_profile_id, attempt_number)`

### responses
- `id` TEXT PK
- `attempt_id` TEXT FK NOT NULL
- `question_id` TEXT FK NOT NULL
- `response_json` TEXT NOT NULL
- `is_answered` INTEGER NOT NULL
- `saved_at` TEXT NOT NULL
- UNIQUE (`attempt_id`, `question_id`)

### results
- `id` TEXT PK
- `attempt_id` TEXT FK UNIQUE NOT NULL
- `total_questions` INTEGER NOT NULL
- `correct_count` INTEGER NOT NULL
- `incorrect_count` INTEGER NOT NULL
- `unanswered_count` INTEGER NOT NULL
- `score_percent` REAL NOT NULL
- `duration_seconds` INTEGER NOT NULL
- `created_at` TEXT NOT NULL

### graph_outbox
- `id` TEXT PK
- `aggregate_type` TEXT NOT NULL
- `aggregate_id` TEXT NOT NULL
- `event_type` TEXT NOT NULL
- `payload_json` TEXT NOT NULL
- `status` TEXT NOT NULL (`PENDING`, `PROCESSING`, `DONE`, `FAILED`)
- `retry_count` INTEGER NOT NULL DEFAULT 0
- `created_at`, `updated_at` TEXT NOT NULL
- `last_error` TEXT NULL

## 3. Relationships

```mermaid
erDiagram
  EXAMS ||--o{ EXAM_REVISIONS : has
  SOURCE_DOCUMENTS ||--o{ PARSER_RUNS : processed_by
  SOURCE_DOCUMENTS ||--o{ EXAM_REVISIONS : source_for
  EXAM_REVISIONS ||--o{ QUESTIONS : contains
  QUESTIONS ||--o{ QUESTION_OPTIONS : offers
  QUESTIONS ||--o{ MATRIX_ROWS : contains
  MATRIX_ROWS ||--o{ MATRIX_CELLS : offers
  EXAM_REVISIONS ||--o{ ATTEMPTS : attempted_as
  USER_PROFILES ||--o{ ATTEMPTS : takes
  ATTEMPTS ||--o{ RESPONSES : records
  ATTEMPTS ||--o| RESULTS : produces
```

## 4. Response JSON shapes

Single-select:
```json
{"selected_option_ids":["option-uuid"]}
```

Multi-select:
```json
{"selected_option_ids":["option-uuid-1","option-uuid-2"]}
```

Matrix:
```json
{"rows":{"row-uuid-1":"choice-a","row-uuid-2":"choice-b"}}
```

Server validates identifiers against the question definition. Do not trust client-supplied correctness.

## 5. Neo4j projection

Nodes:
- `(:UserProfile {id})`
- `(:Exam {id})`
- `(:ExamRevision {id, revisionNumber, contentHash})`
- `(:Question {id, number, type})`
- `(:Attempt {id, attemptNumber, status, startedAt, submittedAt})`
- `(:Result {id, scorePercent, correctCount, incorrectCount, unansweredCount})`

Relationships:
- `(Exam)-[:HAS_REVISION]->(ExamRevision)`
- `(ExamRevision)-[:CONTAINS]->(Question)`
- `(UserProfile)-[:TOOK]->(Attempt)`
- `(Attempt)-[:FOR_REVISION]->(ExamRevision)`
- `(Attempt)-[:ANSWERED]->(Question)` with response metadata only as appropriate
- `(Attempt)-[:PRODUCED]->(Result)`

Do not store sensitive answer-key detail in graph relationships unless there is a defined access-control need. Neo4j projection must be idempotent using MERGE and driven by graph_outbox.

## 6. Indexes and constraints

Create indexes for:
- `exam_revisions(exam_id, status)`
- `questions(exam_revision_id, question_number)`
- `attempts(exam_revision_id, user_profile_id, status)`
- `responses(attempt_id)`
- `graph_outbox(status, created_at)`
Unique constraints listed above must be enforced.

## 7. Migration and integrity notes

- Use Alembic or a controlled SQL migration framework; do not create schema ad hoc in route handlers.
- Store JSON in TEXT with Pydantic validation at application boundary.
- Use transaction boundaries for response upsert and final submission.
- Test foreign-key enforcement and cascade/restrict behavior explicitly.
- Do not cascade-delete submitted attempts or results.
