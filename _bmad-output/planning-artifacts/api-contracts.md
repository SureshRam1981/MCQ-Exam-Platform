# GMEP — API Contract (MVP)

Base URL: `http://127.0.0.1:8000`
Base path: `/api/v1`
Content type: `application/json`, except PDF upload.

## Conventions
- UUID strings for identifiers.
- UTC timestamps in ISO-8601.
- Standard errors: `{"error":{"code":"...","message":"...","details":{}}}`.
- Never return `is_correct`, correct option IDs, answer key or explanations in active-attempt endpoints.
- All attempt endpoints validate status and deadline on the server.

## 1. Import PDF
`POST /imports` — multipart field `file`.
Response `202`:
```json
{"import_id":"uuid","status":"RECEIVED"}
```

`GET /imports/{import_id}`
Returns status, page count, parser status, warning counts and processing summary. It does not publish the exam automatically.

## 2. Draft review
`GET /imports/{import_id}/draft`
Returns draft exam/questions including answer key because this is the review stage, not an active exam.

`PATCH /draft-questions/{question_id}`
Updates prompt, options, question type, answer key, explanation or inclusion status.

`POST /imports/{import_id}/publish`
Request:
```json
{"title":"Example Exam","duration_seconds":3600,"max_attempts":10}
```
Response:
```json
{"exam_id":"uuid","revision_id":"uuid","status":"PUBLISHED"}
```

## 3. Exam catalogue
`GET /exams`
Returns exam ID, title, published revision, question count, duration and available attempt count.

`GET /exams/{exam_id}`
Returns public exam metadata only. Do not expose answer keys.

## 4. Start or resume attempt
`POST /exams/{exam_id}/attempts`
Response:
```json
{
  "attempt_id":"uuid",
  "status":"IN_PROGRESS",
  "attempt_number":1,
  "started_at":"2026-11-10T08:00:00Z",
  "deadline_at":"2026-11-10T09:00:00Z",
  "server_time":"2026-11-10T08:00:00Z"
}
```
If an in-progress attempt exists, return the resumable attempt rather than creating another.

## 5. Active attempt
`GET /attempts/{attempt_id}`
Returns status, deadline, server time, question count, current progress and safe question metadata.

`GET /attempts/{attempt_id}/questions/{question_number}`
Returns prompt, type, options/rows and saved response. Correctness fields are excluded.

`PUT /attempts/{attempt_id}/responses/{question_id}`
Single:
```json
{"selected_option_ids":["option-uuid"]}
```
Multi:
```json
{"selected_option_ids":["option-uuid-1","option-uuid-2"]}
```
Matrix:
```json
{"rows":{"row-uuid-1":"choice-a"}}
```
Response:
```json
{"saved":true,"saved_at":"2026-11-10T08:10:00Z","question_status":"ANSWERED"}
```
Possible errors: `ATTEMPT_CLOSED`, `DEADLINE_EXPIRED`, `INVALID_OPTION`, `SELECTION_COUNT_INVALID`.

`GET /attempts/{attempt_id}/progress`
Returns question numbers and answered/pending state, never correctness.

## 6. Submit and result
`POST /attempts/{attempt_id}/submit`
Response:
```json
{"attempt_id":"uuid","status":"SUBMITTED","result_id":"uuid"}
```
Idempotent: repeated requests return the same final result.

`GET /attempts/{attempt_id}/result`
Only available after submission. Returns summary and review payload.

## 7. History
`GET /exams/{exam_id}/attempts`
Returns attempt number, status, timestamps, score when submitted and remaining attempt count.

## 8. Health
`GET /health`
Returns application status and dependency states without credentials or internal secrets.

## 9. HTTP status conventions
- `200`: read/update success.
- `201`: resource created.
- `202`: asynchronous import accepted.
- `400`: invalid request semantics.
- `404`: unknown resource.
- `409`: state conflict, attempt limit reached, exam not published.
- `413`: upload too large.
- `415`: unsupported media type.
- `422`: schema or validation error.
- `500`: unexpected server error; return correlation ID, not stack trace.
