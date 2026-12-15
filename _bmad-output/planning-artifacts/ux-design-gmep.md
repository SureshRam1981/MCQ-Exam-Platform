# GMEP — UX Design Specification

- Version: 1.0
- Status: Draft for review
- Target: Desktop-first local web application; responsive tablet layout

## 1. UX principles

1. Exam-taking screen prioritizes question content and remaining time.
2. Navigation status is always visible.
3. Answer persistence is explicit; never imply a failed save succeeded.
4. Correct answers and explanations remain hidden during an active attempt.
5. Question types have distinct, accessible controls.
6. Warnings and parser uncertainty are visible before publication.

## 2. Information architecture

- Dashboard
  - Import PDF
  - Available examinations
  - Recent attempts
- Import & parsing
  - Upload/source details
  - Processing status
  - Parse warnings
  - Question review/editor
  - Exam settings
  - Publish revision
- Exam-taking
  - Header: exam title, remaining time, save status
  - Main: question number, type, question text, options/interaction
  - Footer: Previous, Mark for review (future), Next, Submit
  - Right rail: question palette and answered/pending legend
- Results
  - Score summary
  - Correct/incorrect/unanswered
  - Question-by-question review
- Attempt history
  - Attempt number, status, date, score

## 3. Screen specifications

### UX-01 Dashboard
Purpose: show imported exams and recent activity.
Components:
- Primary action: Import PDF.
- Exam list: title, question count, duration, revision, publication state.
- Actions: Configure, Review questions, Start/Resume, View history.
States: empty, loading, import error, ready, unpublished, active attempt.

### UX-02 PDF import
Components:
- File picker and drag/drop zone.
- Accepted format and configured size/page limits.
- Processing status and progress.
- Validation summary with warnings.
Errors: invalid file, encrypted PDF, unsupported content, OCR unavailable, duplicate file.

### UX-03 Question review and exam setup
Layout:
- Left question list with warning indicators.
- Center question preview/editor.
- Right metadata panel: type, options, answer key, explanation, source page, parser confidence.
- Exam settings: title, duration, max attempts (maximum 10).
Actions: Save draft, Exclude question, Validate, Publish.
Blocking conditions: missing duration, invalid answer cardinality, unresolved required fields, unsupported question type.

### UX-04 Active examination
Desktop layout:
- Header: title, question progress, timer, persistence status.
- Main content: question and controls.
- Right navigation rail: numbered question buttons.
- Footer: Previous and Next; Submit is visually distinct and requires confirmation unless timer has expired.
Responsive: navigation rail becomes a collapsible drawer on narrow screens.
Interaction:
- Selecting a radio option saves the response.
- Selecting/deselecting a checkbox saves the response, while enforcing selection limit.
- Matrix rows save independently as one question response.
- Current, answered and pending states are distinguishable by text/icon and shape, not color alone.
- Browser refresh restores the current attempt and deadline.

### UX-05 Submission confirmation
Show answered, unanswered and remaining time (if manually submitted).
Explain that submission is final.
On timeout, skip confirmation and submit automatically.

### UX-06 Results
Summary: percentage, correct, incorrect, unanswered, time taken.
Review list: question, submitted response, correct response, explanation, correctness.
Do not show results until server confirms submission.

### UX-07 Attempt history
List up to ten attempts, with submitted/timed-out/in-progress status.
Allow resume only for valid in-progress attempt.

## 4. Interaction and validation rules

- Single-select: one radio selection.
- Multi-select: checkbox selection; show “Select exactly N” or “Select up to N” based on question definition. MVP parsed questions use exact required count when known.
- Matrix: each row has its own selection control; row completion contributes to question completion.
- Save state: `Saving…`, `Saved`, `Save failed — retry`.
- A question is `ANSWERED` only when its response meets the question's required completion rule; otherwise it is `PENDING`.
- If deadline expires while a save is in flight, server decides based on transaction/deadline validation and UI refreshes authoritative status.
- Manual submission requires confirmation; timed submission does not.

## 5. Accessibility

- All controls have programmatic labels.
- Full keyboard navigation.
- Focus indicator always visible.
- Timer has a text representation and accessible announcement strategy; avoid announcing every second.
- Status is conveyed through text/icon and not color alone.
- Maintain readable contrast and scalable text.
- Error messages are associated with the relevant field.

## 6. UX acceptance checklist

- User can identify current question and remaining time immediately.
- User can navigate directly to any question.
- Answered and pending states are unambiguous.
- A failed save is visible and recoverable.
- User cannot see answer key while taking exam.
- Refresh restores the same attempt and deadline.
- Result review clearly distinguishes user answer and correct answer.
