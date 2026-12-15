# GMEP — Risk Register
Status: Open | Review each phase

| ID | Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|---|
| R-01 | PDF layouts break parser boundaries | High | High | Source-aware parser, preview and manual correction | Parser lead |
| R-02 | Wrong answer keys cause incorrect scores | Medium | Critical | Publication gate, key validation and test fixtures | Product/QA |
| R-03 | OCR introduces text or option errors | High on scanned PDFs | High | Confidence flags, page image comparison | Parser lead |
| R-04 | Matrix/hotspot semantics are misread | Medium | High | Distinguish matrix from image-coordinate hotspot | UX/QA |
| R-05 | Browser refresh resets timer | Medium | High | Server deadline in SQLite, UTC timestamps | Backend |
| R-06 | Concurrent submissions double-count results | Medium | High | Idempotent submission and transactional locking | Backend |
| R-07 | Neo4j unavailable during submission | Medium | Medium | SQLite first, retryable graph sync | Backend |
| R-08 | Source PDF contains confidential/copyrighted content | Unknown | Medium | Local storage, user-controlled uploads, access policy | Product |
| R-09 | Docker cannot reach host Neo4j | Medium | Medium | Explicit host networking config and smoke test | DevOps |
| R-10 | Exam versions change after attempts | Medium | High | Immutable published versions | Backend |

## Escalation
Any risk capable of causing incorrect grading or losing a submitted result blocks release until mitigated or explicitly accepted.
