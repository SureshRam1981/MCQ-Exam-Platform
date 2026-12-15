# GMEP — PDF Input and Parsing Contract

## Input
- User-provided PDF.
- Original file retained privately.
- Generated storage name; original filename retained as metadata.
- SHA-256 fingerprint and file size recorded.
- Configurable upload size and page-count limits.

## Extraction output
Each page extraction record should contain:
- source document ID
- page number (1-based)
- extracted text
- extraction method (`TEXT` or `OCR`)
- extraction warnings
- optional page dimensions

## Parsed question draft
Each question draft should contain:
- question number
- question type
- prompt
- options (key, text, display order)
- correct answer references, if confidently found
- explanation, if present
- matrix rows/choices when applicable
- source page references
- parser version
- confidence and warnings

## Validation
Block publication if:
- prompt is empty
- required option list is empty
- option identifiers are duplicated
- single-select answer count is not exactly one
- multi-select required count is inconsistent
- matrix row answer is missing or ambiguous
- exam duration is absent or invalid
- included question has unresolved mandatory parsing errors

Warn but do not necessarily block if:
- explanation is absent
- OCR confidence is low but user has manually reviewed
- page references span multiple pages
- question numbering is non-sequential but manually confirmed

## Parser safety
- Never infer a correct answer from general knowledge.
- Never silently discard question content.
- Never publish a parser draft without review.
- Preserve source-page references for each question.
- Keep answer-key data out of active-exam API responses.
