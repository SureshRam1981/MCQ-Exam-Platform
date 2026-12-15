# GMEP — Requirements Traceability Matrix

| Requirement | UX | Architecture / Data | Stories | Verification |
|---|---|---|---|---|
| FR-001 PDF import | UX-02 | ImportService, source_documents | 006 | valid/invalid/oversize upload tests |
| FR-002 extraction | UX-02 | ExtractionService, parser_runs | 007,008 | text/scanned PDF tests |
| FR-003 parsing | UX-03 | QuestionParser, questions/options | 009,010 | parser fixture assertions |
| FR-004 review/publish | UX-03 | ExamRevision | 011,012 | invalid draft cannot publish |
| FR-005 single-select | UX-04 | responses/options | 013 | one valid option only |
| FR-006 multi-select | UX-04 | required_selections | 014 | cardinality and exact-set tests |
| FR-007 matrix | UX-04 | matrix_rows/cells | 010,015 | row validation/scoring |
| FR-008 configuration | UX-03 | exam_revisions | 012 | duration and attempt limit tests |
| FR-009 start/resume | UX-04 | attempts | 016 | persisted deadline after restart |
| FR-010 autosave | UX-04 | responses | 019 | save/reload/retry tests |
| FR-011 navigation | UX-04 | progress API | 018 | palette state and direct navigation |
| FR-012 timer | UX-04 | attempts.deadline_at | 017 | browser clock/refresh/expiry tests |
| FR-013 scoring | UX-06 | results | 020 | score reconciliation tests |
| FR-014 review | UX-06 | results/responses | 021 | answer key hidden pre-submit |
| FR-015 history | UX-07 | attempts/results | 022 | max ten and history tests |
| FR-016 Neo4j | — | graph_outbox, graph projection | 004,005 | outage/retry/idempotency |
| FR-017 health | — | health/observability | 001,023 | dependency status tests |

## Release gates
- Every P0 requirement has passing automated tests.
- Every P1 requirement is either implemented or explicitly deferred with product-owner approval.
- No critical/high security issue remains open.
- Parser validation evidence exists for representative PDF layouts.
- SQLite backup/restore has been tested.
