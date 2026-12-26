# LitPrism — Session 18.3: Upload source details for PRISMA-S
> Reference document for Claude Code. Do not modify.
> Covers: backend + frontend
> Prereq: Session 18.2 merged.
> Branch: `feat/upload-prisma-s`
> Next: Session 18.4 (calibrate)

---

## Why
PRISMA-S needs, for every database: its name and platform, the date searched, the full search
string and the record count. API searches already record this; uploaded exports only keep
`source_label` and `search_strategy_used` (both optional, never asked for in the UI).

## Backend
- `upload_records.date_searched` (date, nullable) and `upload_records.platform` (str, nullable,
  e.g. "Ovid", "EBSCOhost", "Elsevier").
- `POST /upload` accepts them as form fields alongside the existing `source_label` and
  `search_strategy_used`. Dry-run response gains `suggested_source` guessed from the file
  (RIS `DB`/`DP` tags, NBIB → "PubMed", filename hints like `embase`, `scopus`, `cinahl`, `wos`).
- `PATCH /projects/{id}/uploads/{upload_id}` to fill the fields in later (owned project only).
- PRISMA-S `.docx` export: one row per upload with database, platform, date, string, count;
  rows with missing fields show "not recorded" in italics. Activity event on import and edit.

## Frontend
In the upload check card ("Checked, not imported yet") add **"Where did this come from?"**:
Database (select of common databases + "Other…", prefilled from `suggested_source`), Platform,
Date searched (date input, default today), Search string (monospace textarea). Fields are
optional but a `Banner` warns "Missing details show as ‘not recorded’ in your PRISMA-S table".
Earlier-uploads table gets an edit action opening the same fields in a dialog.

## Tests
Fields persisted; patch; suggestion heuristics per format; docx rows incl. "not recorded".

## How to test on the preview
Upload an Embase RIS: Database is prefilled "Embase"; fill date and string; import. Export
PRISMA-S: the upload appears as its own row with those values.
