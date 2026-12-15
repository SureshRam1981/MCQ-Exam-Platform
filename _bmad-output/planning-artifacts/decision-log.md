# GMEP — Product and Architecture Decision Log

| ID | Decision | Rationale | Status |
|---|---|---|---|
| D-001 | Modular monolith | Appropriate for local single-user MVP; simpler deployment | Proposed |
| D-002 | SQLite authoritative, Neo4j projection | Transactional correctness and graph exploration without dual-write loss | Proposed |
| D-003 | Immutable published revisions | Keeps historical attempts reproducible | Proposed |
| D-004 | Server-authoritative timer | Browser refresh/clock changes cannot extend exam | Proposed |
| D-005 | Parser review before publication | PDF layouts are variable; prevent incorrect exams | Proposed |
| D-006 | Exact-set multi-select scoring | Clear, deterministic initial policy | Proposed |
| D-007 | Attempt slot consumed at start | Prevent repeated abandon/restart to bypass limit | Proposed |
| D-008 | One active attempt per exam | Simplifies single-user MVP and resume behavior | Proposed |
| D-009 | Durable graph outbox | SQLite commit must not depend on Neo4j availability | Proposed |
| D-010 | No negative marking in MVP | No confirmed requirement; avoid guessing scoring policy | Proposed |

All decisions remain proposals until reviewed and approved by the product owner.
