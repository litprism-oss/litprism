# LitPrism — Session 18.1: Audit trail (activity log, prompt version, reviewer)
> Reference document for Claude Code. Do not modify.
> Covers: backend + frontend
> Prereq: Session 17.5 merged. Read `docs/litprism-ui-redesign.md` first.
> Branch: `feat/audit-log`
> Next: Session 18.2 (full-text exclusion reasons)

---

## Why
RAISE and PRISMA 2020 ask reviews to report how automation was used and who made each decision.
Today `screening_results` keeps `model_used`, `human_decision`, `human_note`, `overridden_at`, but
not the prompt version, not *who* overrode, and there is no project-level history. Sessions
18.2–18.6 all write events, so this lands first.

## Backend

### Schema (`db/models.py` + one Alembic migration)
- New table `activity_events`: `id` (uuid str), `project_id` (FK cascade, indexed), `user_id`
  (FK users, nullable for system events), `kind` (str), `summary` (text, human-readable),
  `detail` (JSON, nullable), `created_at` (tz, server default now, indexed with project_id).
  Rows are append-only: no update or delete route.
- `screening_results.prompt_version` (str, nullable) and `screening_results.overridden_by`
  (FK users, nullable).

### Prompt version
In `packages/litprism-screen` add `PROMPT_VERSION = "1"` next to `_PROMPT_TEMPLATE` in
`prompts.py`, export it, and bump it whenever the template text changes (add a unit test that
hashes the template and fails with "bump PROMPT_VERSION" if the hash changes without the
constant changing). The Celery task stores it on every result.

### `services/activity.py` (new)
`async def record(db, project_id, kind, summary, *, user_id=None, detail=None) -> None` — adds the
row to the caller's session (caller commits). Kinds (constants): `project.created`,
`criteria.saved`, `search.locked`, `upload.imported`, `screening.started`, `screening.paused`,
`screening.resumed`, `screening.cancelled`, `screening.completed`, `screening.failed`,
`decision.overridden`, `fulltext.retrieved`, `export.downloaded`, and later `calibration.*`,
`spotcheck.*` (18.4/18.5).

Call it from the existing routes/tasks for each kind above. Summaries are full sentences in the
UI's voice, e.g. "Changed “Sotagliflozin…” from Exclude to Include", "Saved criteria version 2
(I3 changed, E3 added)". Override stores `overridden_by = current user` and puts the note in `detail`.

### API
- `GET /projects/{id}/activity?kind=&before=&limit=50` → `ActivityEventListOut` (newest first,
  cursor = `before` timestamp+id), with `user` display name/initials. Behind `get_owned_project`;
  add to `PROJECT_ROUTES` in `tests/test_auth.py`.
- `GET /projects/{id}/export/audit-log` (CSV): every screening result with stage, decision,
  confidence, model, prompt version, criteria version, human decision, overridden by, note, times;
  followed by nothing else (events are in the activity endpoint). Add to export router.

### Tests
Each instrumented action writes exactly one event; override stores `overridden_by`; activity
pagination; stranger gets 404; audit CSV columns; prompt-version hash test in the package.

## Frontend
- `types.ts` + `api.ts` + `hooks/useActivity.ts`.
- `/projects/:id/activity` page — board "Activity log": filter chips (All / Overrides / Criteria /
  Runs), table (when, who avatar initials, type badge, summary + detail line), "Export log".
  Turn on the sidebar "Activity log" tool (`ready: true`).
- Overview "Recent activity" card (latest 4 + "See the full activity log").
- Results detail panel footer: "Model · prompt v1 · criteria v2 recorded".

## How to test on the preview
Requires the backend deployed (see "Preview deployments" in `apps/litprism-app/DEPLOY.md`).
1. Save criteria, override a decision with a note → both appear in Activity log with your initials.
2. Overview shows the four latest events. Export → Screening audit log downloads a CSV.
