# GMEP — Product Brief
Version: 1.0 | Status: Draft for approval | Phase: Analysis

## Vision
Build a reusable, local-first examination platform that transforms user-supplied PDF question banks into interactive, timed assessments with trustworthy scoring, review, and attempt history.

## Problem
Static question-bank PDFs are difficult to practice as realistic examinations. Learners must manually track answers, time, progress and scores. PDF formats vary, including answer keys, explanations, multiple-select questions and matrix/hotspot questions.

## Target user
Single local learner/operator in MVP. The user uploads a PDF or supplies a local file path, reviews parsed content, configures duration, takes an exam, and reviews results.

## Value proposition
One reusable application for many PDF question banks; dynamic question count and navigation; accurate answer constraints; configurable time limits; up to ten independent attempts; complete feedback and history.

## MVP capabilities
1. Import PDF and preserve source provenance.
2. Extract text with PyMuPDF; optional OCR fallback for image-only pages.
3. Parse question boundaries, options, correct answers and explanations.
4. Provide preview, error flags and manual correction before publication.
5. Support single-choice, exact-count multiple-choice and yes/no matrix questions; design extensible question schema.
6. Configure exam duration per examination; do not infer it from filename.
7. Render timer, question navigation and answered/pending state.
8. Autosave answers; resume active attempts with unchanged deadline.
9. Enforce ten started attempts per exam version.
10. Score exact-match answers; show percentage, correct, wrong, unanswered and explanations after submission.
11. Persist transactional data in SQLite; optionally synchronize graph analytics to Neo4j Desktop.
12. Run locally on Windows and later in Docker Desktop.

## Success measures
- A representative PDF can be imported, reviewed, corrected and published.
- Every published question has a valid answer key and rendering type.
- The user can complete a timed attempt, refresh without resetting the deadline, submit and view reproducible results.
- Ten-attempt limit and history are enforced for an immutable exam version.
- SQLite retains results if Neo4j is unavailable.

## Constraints
Python 3.12; FastAPI; Jinja2/Bootstrap 5/JavaScript; SQLite; Neo4j Desktop; PyMuPDF; optional Tesseract OCR; pytest/HTTPX; Docker Desktop.

## Out of scope for MVP
Multi-user identity and cloud hosting; payments; AI-generated answers; proctoring; native mobile apps; adaptive testing.

## Open validation items
Actual question count, pages, OCR needs, and format coverage of `Q1-Q125-unlocked.pdf` must be measured; source filename is not authoritative. The PDF is not assumed fully parseable until audited.

## Phase 1 decision
Proceed to detailed PRD only after product scope, PDF acceptance rules and unresolved risks are reviewed.
