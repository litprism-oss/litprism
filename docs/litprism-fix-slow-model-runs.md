# LitPrism — Fix: slow models are not "Timed out" while they make progress

> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/backend/` (and `packages/litprism-screen/` if needed)
> Prereq: `fix/daily-quota` built on `feat/ui-redesign`.
> Branch: `fix/slow-model-runs` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Problem (2026-12-30)

`api/benchmarks.py: _expire_stale` marks a live benchmark run `failed` / "Timed out" when it was
**created** more than 30 minutes ago (`_STALE_AFTER`), however much progress it is making. A
slower model such as `gemma-4-31b-it` (≈ 1 min per call, it thinks before answering) needs
35–70 min for 110 records, so it would always be cut off. The developer wants to compare Gemma
because its free daily limits are higher.

## Fix

- `benchmark_runs` gains `progress_at` (datetime, nullable). The benchmark task sets it when the
  run starts and every time `processed` changes (throttle writes to at most one per 10 s).
- `_expire_stale`: a live run is stale when `coalesce(progress_at, created_at)` is older than
  30 min (no progress for 30 min), not when it was created 30 min ago. Batch runs keep their
  26 h rule; `paused` runs (from `fix/daily-quota`) are skipped.
- The benchmark task checks its run's status between records and stops if it was marked failed
  or cancelled (keep this if `fix/daily-quota` already added it).
- Check the screening watchdog uses progress the same way (it should already; if it uses the
  start time, apply the same rule with the existing progress fields).
- The Benchmarks card and "Running now" show "82 of 110" from `processed` for live runs, so a
  slow run visibly moves (if not already).
- Migration only adds; new revision after the single head.

## Tests

A run created 45 min ago with `progress_at` 2 min ago is not expired; one with no progress for
31 min is; batch and paused runs unaffected; the task stops when its run was marked failed;
`progress_at` written on progress (throttled). `test_migrations.py`.

## How to test on the preview

Benchmarks → Wilson disease → Baseline → Model `gemma-4-31b-it` → Run. It takes about an hour;
the count keeps rising and the run finishes instead of "Timed out".
