# LitPrism — Feature: "Running now" in the notification bell

> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/backend/` and `frontend/`
> Prereq: `feat/notifications` and `feat/batch-screening` built on `feat/ui-redesign`.
> Branch: `feat/running-tasks` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Why

Decision from the developer (2026-12-30): besides "finished" notifications, the bell should show
which tasks are **running right now** and how far along they are, across all of the person's
reviews, so they don't have to open each review to check.

## API

`GET /tasks/active` → `{ "tasks": [ActiveTaskOut] }`, newest first. Pure read, no LLM, cheap
(one query per kind; index-friendly filters). Only projects the user can open (owner or member;
under `AUTH_DISABLED` every project, as elsewhere). Add the route to `tests/test_auth.py`.

`ActiveTaskOut` (in `api/schemas.py`, mirrored in `types.ts`): `kind`, `project_id`,
`project_name`, `title`, `done` (int | null), `total` (int | null), `errors` (int),
`started_at`, `detail` (str | null, plain words), `link` (app path), `run_id` (str | null).

Kinds and where they come from (check the real status values in the code before writing):

| kind | Source | title / detail |
|---|---|---|
| `screening` | `screening_runs` with status `running`/`pending`, `mode="live"` | "Abstract screening" or "Full-text screening"; done = `screened_count`, total = `total_articles`; detail "Retrying 12 records that failed" while the automatic second pass runs |
| `batch_screening` | same, `mode="batch"` | "Batch screening"; detail "Waiting for Google · last checked 10:30" (from `batch_checked_at`, job states) |
| `benchmark` | `benchmark_runs` not completed/failed | "Benchmark: <dataset> · <strategy>"; done/total if tracked, else null |
| `fulltext` | articles of the project with `fulltext_status` in the in-progress values (one task per project) | "Fetching full texts"; done = finished in this pass, total = queued + finished, if derivable; else counts only |
| `search` | `search_runs` with status running | "Searching <sources>" |

Stale rows (a run marked running but older than the watchdog's limit with no progress) are left
to the watchdog; this endpoint just reports.

## Frontend

- **Bell**: while any task runs, show a small animated ring around the bell (respect
  `prefers-reduced-motion`: a static dot instead) and an accessible label "2 tasks running".
- **Popover** gets a section **Running now** above the notifications: one row per task with the
  project name, title, a progress bar (`done/total`; an indeterminate bar when total is null or
  for batch), "82 of 150", "about 3 min left" (estimate from rate since `started_at`, shown only
  after 10 records and 30 s), the `detail` line, and errors if any. Click → `link`.
  Empty: the section is hidden.
- `useActiveTasks` hook: polls `GET /tasks/active` every 10 s while the list is non-empty or the
  popover is open, every 60 s otherwise; when a task disappears from the list, invalidate
  notifications (its "finished" message is likely there) and that project's queries.
- Mobile: the same popover content in the existing mobile layout.
- Keep every existing loading status on the pages themselves.

## Out of scope

- Cancelling from the bell (cancel stays on the task's page); a separate tasks page.

## Tests

Backend: each kind appears while running and disappears when done; other users' projects never
appear; batch detail text; auth test. Frontend build, lint, Vitest (ring only when tasks run,
row text, indeterminate bar when total is null, ETA hidden early).

## How to test on the preview

1. Start screening in a review (or a benchmark run). Open the bell: "Running now" shows it with
   a moving progress bar; the bell has a ring.
2. Open another page or review; the bell still shows it.
3. When it finishes, the row disappears and a "finished" notification appears below.
