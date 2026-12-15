# Generic MCQ Examination Platform (GMEP)

Local-first PDF-to-exam application. Phase 1 contains analysis documents only; no running application has been implemented in this package.

## Documentation
- Product brief: `_bmad-output/planning-artifacts/product-brief-gmep.md`
- Project context: `_bmad-output/planning-artifacts/project-context.md`
- Stakeholder requirements: `_bmad-output/planning-artifacts/stakeholder-requirements.md`
- Feasibility: `_bmad-output/planning-artifacts/feasibility-assessment.md`
- Risks: `_bmad-output/planning-artifacts/risk-register.md`
- Readiness gate: `_bmad-output/planning-artifacts/phase-1-readiness-checklist.md`
- Input contract: `docs/analysis/pdf-input-contract.md`
- Question types: `docs/analysis/question-type-catalog.md`

## Setup (Windows PowerShell)
```powershell
mkdir C:\Projects\mcq-examination-platform -Force
cd C:\Projects\mcq-examination-platform
# Copy the files from this package into the project directory.
node --version
npm --version
npx bmad-method install
```

Use BMad v6.12 stable; v7 was preview alpha at the time this package was drafted. BMad installation creates its own `_bmad` files. Do not manually replace those generated files with this documentation.

## Next action
Copy your authorized PDF into `data/samples/Q1-Q125-unlocked.pdf`, review Phase 1 documents, then run a source PDF audit before claiming the parser works.
