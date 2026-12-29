# LitPrism — Fix: duplicate screening, retries that make new runs, impossible progress

> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/backend/` and `apps/litprism-app/frontend/`
> Prereq: everything on `feat/ui-redesign` up to `feat/sample-review`. Read CLAUDE.md
> (criteria versioning, resume via `get_unscreened_articles()`, tombstones).
> Branch: `fix/screening-runs` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## What the developer saw (2026-12-29, sample review, 150 articles)

The Screen abstracts page showed two runs: "done · 252 of 150" and "done · 50 of 2". The four
count tiles showed 3 / 27 / 19 / 1 (= 50). Clicking **Retry failed** added a row to Screening
runs, which means nothing to a user.

## What happened (server logs and database, run `d503891c`)

1. 22:41 the run dispatched 150 articles in 3 chunks of 50 (worker concurrency 2).
2. 22:48, while it was still running, the user clicked **Retry failed** (the banner shows during a
   run). `POST …/retry-failed` deleted the tombstones and created a **new** run with
   `total_articles = 2`, and its coordinator dispatched **every** article still unscreened under
   the criteria (about 100), the same ones the first run's chunks were working on.
3. 22:52 the watchdog found the first run "stuck" (queue empty; its articles were in flight under
   the other run id, and chunks waiting on `self.retry(countdown)` are invisible to
   `inspect().active()/reserved()`) and re-dispatched it: a third pass.
4. The idempotency check in `_run_chunk` is check-then-insert, so concurrent chunks both pass it.

Result: 298 abstract results for 150 articles, 101 articles with 2–3 results. `screened_count`
adds every chunk's work, so it exceeds `total_articles`. The tiles show the latest run only.

---

## Fixes (one commit each, each with a test that fails before it)

### 1. One result per article, criteria version and stage (database)

- Migration (new revision id; `down_revision` = current single head; `tests/test_migrations.py`
  must pass):
  1. **Clean existing duplicates** in `screening_results`: per `(article_id, criteria_id, stage)`
     keep one row: the one with `human_override = true` if any (newest of those), else the newest
     row whose `decision != 'error'`, else the newest row. Delete the rest. Write it in SQL that
     works on PostgreSQL (production) and SQLite (tests).
  2. Recompute `screening_runs.screened_count` = number of remaining results with that
     `screening_run_id`, and `error_count` = those with `decision = 'error'`.
  3. Add a **unique index** on `(article_id, criteria_id, stage)`.
- `_run_chunk` and `write_tombstone` insert with **on-conflict-do-nothing** (dialect insert for
  PostgreSQL and SQLite) and count only rows actually inserted. Drop the check-then-insert
  reliance (keep the pre-check only as a shortcut).
- A full-text result for the same article is a different `stage`, so it is unaffected. Overrides
  update the existing row (unchanged).

### 2. One active run per project and stage

`POST …/screening` and `POST …/retry-failed` return **409** with a plain message ("Screening is
still running. Wait for it to finish, or pause it.") when a run for that project and stage is
`pending` or `running`. The frontend shows that message; it never starts a second run.

### 3. Retry failed reuses the run (no new row)

`POST …/screening/runs/{run_id}/retry-failed`:
- only for a run that is not `pending`/`running` (else 409, as above);
- deletes that run's error tombstones, subtracts them from its `error_count` (and from
  `screened_count`, since they were counted when written), sets the **same run** back to
  `running` with `resumed_at = now`, and dispatches the coordinator for **that run id**;
- the coordinator then screens only what is unscreened under the criteria: after fix 2 nothing
  else can be in flight, so that is exactly the failed articles;
- response keeps `RetryFailedOut` with `run_id` = the same run. No `ScreeningRun` is created.
- Activity log: "Retried N articles that could not be screened."

### 4. Watchdog sees scheduled retries

In `tasks/watchdog.py`, include `inspector.scheduled()` (tasks waiting on a countdown/ETA) in the
in-flight list. Also skip a run if any other run of the same project and stage is in flight (belt
and braces after fix 2). Test: a run whose only chunk is in `scheduled()` is not re-dispatched.

### 5. Progress and tiles never show impossible numbers

- Progress shown for a run is `min(screened_count, total_articles)`; the percentage is capped at
  100. With fixes 1–3 the counters are correct anyway; the cap is defensive.
- The four tiles on Screen abstracts (Include / Exclude / Uncertain (kept) / Failed) show the
  **review's** current numbers for the stage under the active criteria (distinct articles,
  effective decision: `human_decision` when `human_override`), not the latest run's. Reuse the
  existing counts endpoint if it already gives these; otherwise add the counts to the existing
  screening summary response (schemas.py ↔ types.ts).
- Runs list: each row reads "done · 150 of 150" style, from the capped numbers.

### 6. Retry failed only when it makes sense (UI)

- The "N articles could not be screened" banner and its **Retry failed** button appear only when
  the run is not running. While it runs, failed articles are counted in the Failed tile only.
- After a retry the same run row shows "running" again, then "done"; the list does not grow.

## Tests

Backend (pytest, in-memory SQLite, mocked `screen_coordinator.delay` / `Screener.from_env`):
- two chunks screening the same article concurrently (or one after the other with the pre-check
  bypassed) leave exactly one result; `screened_count` counts one;
- `retry-failed` on a finished run: no new `ScreeningRun`, tombstones gone, same run `running`,
  counters adjusted, coordinator called with that run id;
- `retry-failed` and `POST …/screening` while a run is running → 409;
- migration test: build duplicates (override, error, plain), run upgrade, expect the right
  survivor per article and the recomputed counters (use the Alembic upgrade on a temp SQLite);
- watchdog skips a run whose chunk is only in `scheduled()`.

Frontend (Vitest): progress label and percentage capped; banner hidden while running.

## How to test on the preview

1. Your reviews → sample review → **Start over** (a fresh sample) → Screen the 150 abstracts.
2. While it runs: no **Retry failed** button; tiles grow towards 150 in total.
3. When done: runs list has one row, "done · 150 of 150"; the tiles add up to 150.
4. If some failed: **Retry failed** → the same row runs again; still one row afterwards.
5. The old sample review (the one with 252 of 150) now shows 150 results after the deploy's
   migration; its extra retry rows may remain in the list.
