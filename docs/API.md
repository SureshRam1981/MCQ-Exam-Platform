# API reference (summary)
Copyright © 2026 Superimpose Technology Private Limited.

Base `/api/v1`. JSON. Authenticate with `POST /auth/login`; the session cookie is then sent automatically. All non-GET calls need header `X-Requested-With: gmep`. Errors: `{"error":{"code","message","details"}}`. Full interactive schema at `/docs` when not in production.

| Method & path | Role | Purpose |
|---|---|---|
| `GET /auth/config` | public | `{self_registration}` |
| `POST /auth/login` `{email,password}` | public | sign in (429 `ACCOUNT_LOCKED`) |
| `POST /auth/register` | public if enabled | create candidate |
| `POST /auth/logout`, `GET /auth/me`, `POST /auth/password` | user | session |
| `GET/POST /admin/users`, `PATCH /admin/users/{id}` | admin | manage users (role, active, password) |
| `POST /imports` (multipart `file`) | admin | upload; **202**, parsing runs in a worker |
| `GET /imports`, `GET /imports/{id}` | admin | list / status: `RECEIVED→PROCESSING→PARSED \| FAILED` |
| `POST /imports/{id}/reparse`, `DELETE /imports/{id}?force=` | admin | re-queue / remove |
| `GET /imports/{id}/draft`, `GET /exam-revisions/{id}/draft` | admin | review (includes answers) |
| `PATCH /draft-questions/{id}` | admin | edit a question |
| `POST /imports/{id}/publish`, `POST /exam-revisions/{id}/publish` | admin | publish `{title,duration_seconds,max_attempts,confirm_reviewed:true}` |
| `POST /exams/{id}/revisions` | admin | new draft revision |
| `GET /exams` | user | published exams + my attempt counts |
| `POST /exams/{id}/attempts` | user | start (201) or resume (200) |
| `GET /attempts`, `GET /attempts/{id}` | owner | history / active attempt (no answers) |
| `PUT /attempts/{id}/responses/{qid}` `{selected}` or `{rows}` | owner | autosave |
| `POST /attempts/{id}/submit`, `GET /attempts/{id}/result` | owner | finish / review with key |
| `GET /questions/{id}/images/{n}` | user | question image |
| `GET /health/live`, `/health/ready` | public | probes |
