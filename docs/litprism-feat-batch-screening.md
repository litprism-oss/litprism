# LitPrism — Feature: batch screening (cheaper, slower) with Gemini's Batch API

> Reference document for Claude Code. Do not modify.
> Covers: `packages/litprism-screen/`, `apps/litprism-app/backend/`, `frontend/`
> Prereq: `feat/notifications` built on `feat/ui-redesign`.
> Branch: `feat/batch-screening` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Why

Decision from the developer (2026-12-30): offer a **Batch** mode for screening. Google's Batch
API costs less than normal calls and has its own, much larger limits (no rate-limit errors), but
results come back later (usually within hours, at most 24 h). The person starts it, leaves, and
is notified in the app and by email (`feat/notifications`) when it is done. The live status stays.

## Package: `litprism.screen.batch`

- Dependency: `google-genai` (official Google SDK) in `packages/litprism-screen`. Check the
  installed version's docs/source for the exact names before writing code; the shape is roughly
  `genai.Client(api_key=…).batches.create(model=…, src=[inline requests], config={display_name})`,
  `.batches.get(name=…)`, `.batches.cancel(name=…)`, job states `JOB_STATE_PENDING / RUNNING /
  SUCCEEDED / FAILED / CANCELLED / EXPIRED`, and inline responses in request order.
- Only for `GeminiConfig`. `supports_batch(config) -> bool`; other providers → False.
- `build_requests(articles, criteria, stage, strategy)`: the **same prompts** as live screening
  (baseline, and the single-round benchmark strategies: two-pass = two requests per record,
  per-criterion, few-shot) with JSON output and the same sampling rules (`sampling_settings`;
  no seed for Gemini). Each request carries its article id (keep a parallel id list if the SDK
  has no per-request key).
- `submit(config, requests) -> list[str]` splits into jobs of at most 1,000 requests and under
  15 MB each; returns job names.
- `parse(config, job, ids, …) -> list[ScreeningResult]`: each response text goes through the same
  parsing, grounding and decision code as live screening (refactor `Screener._screen_one` so the
  prompt-building and the response-to-result step are separate functions used by both paths).
  A per-request error or unparsable reply → a result with `decision="error"` and the reason.
- Unit tests with fake SDK objects (no network): request building, splitting, ordering, parse,
  per-request errors.

## Backend

- `screening_runs` gains `mode` (str, default `live`), `batch_jobs` (JSON list of
  `{name, state, request_count}`), `batch_submitted_at`, `batch_checked_at` (nullable).
  `benchmark_runs` gains `mode` and `batch_jobs` the same way. Migration only adds.
- `POST /projects/{id}/screening/run` (and the benchmark run route) accept `mode: "live" |
  "batch"`. `batch` with a provider that can't → 422 "Batch needs a Gemini model."
  Unscreened records are collected exactly as today (`get_unscreened_articles()`); no-abstract
  records get their `uncertain` result immediately without a request.
- Submitting runs in a Celery task. If Google refuses (e.g. the key's tier doesn't allow batch,
  quota) → run status `failed` with Google's message in plain words, and the UI offers
  "Screen normally instead".
- **Poller**: a beat task every 5 min (`tasks.batch.poll_batches`) checks every batch run's jobs,
  updates `batch_checked_at` and job states, and when a job succeeds stores its results (same
  unique index and counters as live runs, idempotent if it runs twice). When all jobs are
  final: records that came back as transient errors, or were in a failed/expired job, go through
  the **existing automatic second pass with live calls**; then the run completes and
  `notify(kind="batch_done")` fires (always emailed under the `long` setting).
- The **watchdog must skip** `mode="batch"` runs (it would otherwise re-dispatch them).
- `POST /projects/{id}/screening/runs/{run_id}/cancel` for a batch run cancels its jobs; records
  not yet stored stay unscreened.
- One active run per stage still applies (a batch run counts as active).
- Escalation strategies stay live only (they need two rounds).

## Frontend

- Screening page start dialog: choice **"Now"** (today) or **"Batch: cheaper, results within 24
  hours"**, one sentence each. Batch is shown only when the server says the model supports it
  (`supports_batch` in the existing settings/config response). Same choice on the Benchmarks run
  button.
- While a batch run is active, the existing progress area shows a batch status card instead of
  the per-record progress bar: "Sent to Google's batch service · 150 records · submitted 10:02 ·
  last checked 10:30 (every 5 minutes). Usually a few hours, at most 24 hours." with an
  indeterminate bar, job states in plain words (Waiting / Running / Done / Expired), a **Cancel**
  button, and the line from `feat/notifications`: "You can leave this page. We'll notify you
  when it's done." When results are being stored or the live second pass runs, the normal
  progress bar and busy-AI banner return.
- Runs list shows "Batch" next to the run.

## Out of scope

- Batch for providers other than Gemini; batch for full-text retrieval.
- The autopilot never calls a real LLM or the real Batch API.

## Tests

Package as above; backend: submit with a mocked client, poller stores results once, mixed job
outcomes → live second pass, cancel, watchdog skips batch runs, 422 for non-Gemini, notification
on completion; `test_migrations.py`; frontend build, lint, Vitest (status card text, Batch
option hidden when unsupported).

## How to test on the preview

1. Open a review with unscreened records → Screen → choose **Batch** → Start.
2. The status card appears with "submitted" and "last checked" times. Close the tab.
3. Within hours you get an email and a bell notification; the results look like a normal run.
4. If Google refuses batch for your key, the run shows the reason and "Screen normally instead".
