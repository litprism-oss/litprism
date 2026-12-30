# LitPrism — Fix: stop and pause when the AI's daily limit is reached

> Reference document for Claude Code. Do not modify.
> Covers: `packages/litprism-screen/` and `apps/litprism-app/backend/` and `frontend/`
> Prereq: `feat/running-tasks` built on `feat/ui-redesign`.
> Branch: `fix/daily-quota` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## What happened (2026-12-30)

A Wilson disease benchmark ran for over an hour and ended "Timed out". Every Gemini call had
been refused within milliseconds with a 429:

```
RateLimitError  "You exceeded your current quota"
quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier   quotaValue: 500
retryDelay: 65288s
```

The free tier allows 500 requests per day per project per model; it resets at midnight
America/Los_Angeles. `is_transient` treats every 429 as a short rate limit, so each call was
retried 6 times (waits capped at `_MAX_RATE_LIMIT_WAIT`) for an hour, the API's
`_expire_stale` then marked the run "Timed out", and the Celery task may still have been
retrying. The message was wrong and the hour was wasted. Reviews (screening runs) hit the same
path.

## Package (`litprism.screen.llm`)

- New exception `DailyQuotaExceeded(Exception)` with `resume_at: datetime` (UTC) and `model`.
- `is_daily_quota(exc) -> bool`: true for a rate-limit error whose text contains `PerDay`
  (e.g. `GenerateRequestsPerDayPerProjectPerModel`), or whose retry hint is over 10 minutes.
- `resume_at`: now + the retry hint + 2 minutes when present; otherwise the next midnight
  America/Los_Angeles + 2 minutes (`zoneinfo`).
- In `_call_with_retry`: a daily-quota error is **not retried**; raise `DailyQuotaExceeded`
  at once. Every other transient rule stays as it is.
- Strategies and the batch path let it propagate (no `error` result for that record: the
  record stays unscreened).
- Unit tests: the exact Google 429 text above → daily (resume_at ≈ now + 65288 s); a 429 with
  `retryDelay: 30s` and no `PerDay` → still transient and retried; no hint + `PerDay` → next
  Pacific midnight; not retried (call count 1).

## Backend

- New status `paused` for `screening_runs` and `benchmark_runs`, with `paused_reason` (str,
  nullable) and `resume_at` (datetime, nullable). Migration only adds.
- Screening coordinator / chunk tasks and the benchmark task catch `DailyQuotaExceeded`: stop
  dispatching, keep every stored result, set `paused`, `paused_reason="daily_limit"`,
  `resume_at`, and `notify(kind="paused_daily_limit")`: "Paused: the AI's daily free limit is
  reached. LitPrism continues by itself at 09:00." (time shown in the recipient's time zone if
  known, else "09:00 Zurich time" style using `Europe/Zurich` as the default; keep it a setting).
- A paused run counts as active (one active run per stage still holds); the watchdog and
  `_expire_stale` skip `paused` runs.
- Beat task every 5 min `tasks.quota.resume_paused`: for runs with `resume_at <= now`, set them
  back to `running` and continue them through the existing resume path
  (`get_unscreened_articles()` for screening; for benchmarks, continue with the records not yet
  scored, keeping the ones done). If the limit is still reached, it pauses again with a new
  `resume_at` (no notification spam: at most one "paused" notification per run per day).
- `POST …/runs/{id}/resume` (screening) and `POST /benchmarks/runs/{id}/resume`: "Try now",
  e.g. after the developer deployed another API key. Member only.
- Cancel works on paused runs.
- Fix the benchmark task: when `_expire_stale` marks a run failed, the running task must notice
  (check the status between records) and stop.
- Daily call counter: count calls per model per Pacific day in Redis
  (`llm_calls:<model>:<YYYY-MM-DD>`, expires after 2 days). Optional env `LLM_DAILY_LIMIT`
  (int; unset = unknown). The run-start endpoints return `daily_calls_used` and, when the limit
  is set, `daily_calls_left`. Pass `LLM_DAILY_LIMIT` from a GitHub variable in `make-env.sh` and
  `deploy-server.yml`.

## Frontend

- Paused runs (screening page, benchmark card, "Running now" in the bell) show an amber
  status: "Paused: the AI's daily free limit is reached. Continues by itself at 09:00
  (in 14 h)." with **Try now** and **Cancel**. Keep the existing progress numbers visible.
- Replace "Timed out" for this case; generic timeouts keep their message.
- Before starting a run, when `daily_calls_left` is known and smaller than the estimated
  calls: "This run needs about 110 AI calls; about 40 are left today. It will pause when the
  limit is reached and continue tomorrow." The button still works.
- api.ts / hooks / types as usual.

## Out of scope

- Rotating between several API keys or projects to get around free limits (not built: likely
  against the provider's terms).
- Reading the remaining quota from Google (no API for it on the free tier).

## Tests

Package as above; backend: run pauses on `DailyQuotaExceeded` with results kept, beat resumes
after `resume_at`, re-pause without a second notification the same day, Try now, cancel paused,
watchdog/expire skip paused, benchmark task stops when marked failed, counter and
`daily_calls_left`; `test_migrations.py`; frontend build, lint, Vitest (paused banner text, the
pre-run warning).

## How to test on the preview

Hard to trigger on purpose. When the daily limit is hit: the run shows "Paused … continues by
itself at 09:00", the bell and an email say so, and the next morning it finishes by itself.
After deploying a different API key, **Try now** continues at once.
