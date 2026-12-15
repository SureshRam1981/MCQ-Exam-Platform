# GMEP — Stakeholder Requirements
Status: Draft | Owner: Product

| ID | Requirement | Priority | Acceptance evidence |
|---|---|---|---|
| SR-01 | Import a user-selected PDF file or accessible local path | Must | Valid PDF accepted, invalid input rejected |
| SR-02 | Derive questions/options/answers/explanations dynamically | Must | Parsed preview shows source references and validation state |
| SR-03 | Do not assume question count from filename | Must | Count comes from verified parsed records |
| SR-04 | Render single-answer questions as radio buttons | Must | Exactly one choice saved |
| SR-05 | Render choose-N questions as checkboxes | Must | Selection count enforced and validated server-side |
| SR-06 | Support yes/no matrix and hotspot-style items | Must | Rows render and grade against row-specific key; unsupported graphical hotspots are flagged |
| SR-07 | Show current, answered and pending question navigation | Must | Click any question to navigate |
| SR-08 | Allow configurable exam duration | Must | Duration persisted with exam version |
| SR-09 | Preserve timer and answers across refresh | Must | Reload shows same deadline and saved responses |
| SR-10 | Allow up to 10 independent attempts | Must | 11th start rejected; history remains accessible |
| SR-11 | Show post-submit scoring and explanations | Must | Percent, correct, wrong, unanswered and per-question review |
| SR-12 | Keep exam state and history in SQLite | Must | Submission survives Neo4j outage |
| SR-13 | Integrate Neo4j Desktop for graph relationships | Should | Successful sync or retryable failure recorded |
| SR-14 | Run on Windows locally, then Docker Desktop | Must | Local smoke test and Docker smoke test |
| SR-15 | Preview and correct parser errors before publishing | Must | Unvalidated questions cannot enter a live exam |

## Stakeholder
Single-user operator/learner in MVP. Product owner approves parsing policies and the meaning of an attempt.

## Assumptions
Started attempts count toward the ten-attempt limit; full question grading is exact-match; matrix answers are graded as a complete question. These are proposed operational defaults for explicit sign-off.
