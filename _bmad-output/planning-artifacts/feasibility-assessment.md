# GMEP — Feasibility Assessment
Status: Preliminary; no implementation or PDF-wide benchmark has been run.

## Technical assessment
| Area | Feasibility | Evidence needed |
|---|---|---|
| FastAPI + Jinja2 UI | High | Navigation/timer prototype |
| SQLite transactional persistence | High | Transaction and idempotency tests |
| Neo4j Desktop synchronization | High with local configuration | Driver connection and outage tests |
| PyMuPDF text extraction | Conditional on source PDF | Page-by-page extraction audit |
| OCR fallback | Conditional | Tesseract install and OCR quality sample |
| Multiple-select parsing | Conditional | Explicit choose-N marker detection |
| Matrix/hotspot parsing | Medium/variable | Sample coverage; visual hotspots may need manual mapping |
| Docker Desktop | High with host Neo4j caveats | Networking and volume smoke tests |

## Key feasibility decisions
- Parser is best-effort and never silently publishes uncertain questions.
- Preserve PDF page number and original text/asset references.
- Graphical hotspot images requiring coordinate-based selection are not equivalent to yes/no matrix rows; support them only after specific UI and answer-key mapping is verified.
- A manual review/repair workflow is mandatory, not optional.
- Docker must connect to a host-accessible Neo4j endpoint; `localhost` inside a container refers to the container, not the Windows host.

## Proof-of-concept exit criteria
Extract all pages from the supplied sample; identify question types; produce a discrepancy report for missing/duplicate numbers, options and keys; manually validate representative items; demonstrate one complete scored attempt.
