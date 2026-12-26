# LitPrism — Session 18.6: Reporting AI use (PRISMA split, methods text)
> Reference document for Claude Code. Do not modify.
> Covers: backend + frontend
> Prereq: Session 18.5 merged.
> Branch: `feat/reporting-ai`
> Next: — (redesign complete; update CLAUDE.md status tables)

---

## Why
PRISMA 2020: "If automation tools were used, indicate how many records were excluded by a human
and how many by automation tools." RAISE: report the tool, model, version, prompts and human
oversight. All the data exists after 18.1–18.5; this session reports it.

## Backend
- `PRISMAFlowCountsOut` gains `excluded_by_automation`, `excluded_by_human`,
  `automation_excluded_spotchecked` (abstract stage; a model exclude later overridden counts for
  the human's final decision).
- `GET /projects/{id}/methods-text` → `{text, placeholders: [..]}`: a paragraph assembled from
  real project data (databases + dates from search runs and uploads, duplicates removed, records
  screened, model name from `model_used` + `prompt_version`, criteria version and count,
  calibration kappa if any, uncertain decided by a human, spot-check size and agreement,
  full-text counts and reasons, LitPrism version). Unknowns become `[BRACKETED]` placeholders,
  never invented. Deterministic string building, **no LLM**.
- PRISMA flow `.docx`/SVG include the automation/human split.
- Pre-publish checklist endpoint `GET /projects/{id}/report-readiness` → list of
  `{key, ok, detail, fix_url}`: uncertain all decided; spot-check complete; all full texts
  retrieved or marked; every full-text exclusion has a reason; no stale results; uploads have
  source details.

## Frontend
- PRISMA page: excluded box shows "By automation, checked by random spot-check (n)" and "By a
  reviewer (n)"; checklist card from `report-readiness` with fix links.
- Export page: "Methods text: how AI was used" card — read-only text with placeholders
  highlighted, Copy button, note "Drafted from your project's real settings, in line with RAISE".
  Reporting card adds "Screening audit log (CSV)" (18.1 endpoint).

## Tests
Split counts across override scenarios; methods text with full data and with gaps (placeholders);
readiness items flip as data changes.

## How to test on the preview
Finish a small review end to end: PRISMA shows automation vs human counts and a green checklist;
Export shows a methods paragraph naming your databases, dates, model and spot-check.
