# Administrator guide – `/admin/`
Copyright © 2026 Superimpose Technology Private Limited.

1. **Sign in** with your administrator account (first one comes from `GMEP_BOOTSTRAP_ADMIN_*`).
2. **Upload** a PDF on *Imports & Publish* (drag-and-drop or choose a file). It uploads instantly and parses in the background; the list shows *Received/Processing* and refreshes itself. A file already imported is rejected as a duplicate.
3. **Review** the draft: questions needing attention (warnings, missing answers, excluded) are flagged. Open a question to edit the prompt, options, correct answers, matrix statements, explanation, or to exclude it. Numbering gaps/duplicates are reported at the top.
4. **Publish**: set the **exam number** (unique, e.g. `AZ-104`; required the first time), the exam name, duration and maximum attempts, tick *I have reviewed this draft*, publish. Published revisions are immutable; use *Create new revision to edit* to change a live exam (candidates mid-attempt keep the old one).
5. **Re-parse** discards the unpublished draft (and your edits) and parses the PDF again. **Delete** removes the file and everything built from it; if attempts exist you must confirm twice.
6. **Exams & Access**: lists every exam with number, name, status and access. *Edit details* changes the name/number. *Manage access* chooses **Everyone** or **Only selected candidates** – search the candidate list, tick users (or *Select shown*), save. New exams start as *selected candidates only* with nobody selected, so assign people after publishing. Removing someone hides the exam from them and stops new attempts; their past results stay visible. Administrators can always take any exam.
7. **Users**: add candidates/administrators, disable/enable accounts, reset passwords. You cannot disable or demote yourself. Any change signs that user out everywhere.
8. **Change password** and **Sign out** are in the top bar.

Tips: image-based hotspot/matrix questions need the OCR extra on workers; otherwise they are excluded for manual entry.
