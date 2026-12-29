# LitPrism — Fix: screening fails on busy or rate-limited LLMs, and answers drift between runs

> Reference document for Claude Code. Do not modify.
> Covers: `packages/litprism-screen/` and `apps/litprism-app/backend/`
> Prereq: `fix/screening-runs` built on `feat/ui-redesign`.
> Branch: `fix/screening-reliability` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## What the developer saw (2026-12-29)

The sample review (150 records) and the Wilson benchmark on the same 150 records gave different
numbers. The review had **25 errors**, the benchmark 2. From the database, the 25 were:
16 × Gemini `503 Service Unavailable` (model overloaded), 8 × `429` rate limit, and 1 × `429`
that litellm raised as `BadRequestError`. Over the articles both got an answer for, the decision
shares are close (include 16 % vs 14 %, uncertain 17 % vs 13 %, exclude 68 % vs 73 %); the rest of
the gap is the model answering borderline abstracts differently on each call.

## Causes in the code

- `litprism/screen/llm.py`: `_RETRY_ATTEMPTS = 3`, and only `RateLimitError` /
  `ServiceUnavailableError` are retried. A 429 or 503 that arrives as another exception type is not
  retried at all. Overload spells often outlast three tries.
- `tasks/screening.py`: the coordinator dispatches **all** chunks at once. With worker concurrency
  2 and `LLM_CONCURRENCY` 3, six calls hit Gemini together.
- No temperature or seed is sent, so every run samples differently.

---

## Fixes (one commit each, each with a test that fails before it)

### 1. Retry every transient LLM failure, longer (package)

- Retry when the exception is `RateLimitError`, `ServiceUnavailableError`, `InternalServerError`
  or `APIConnectionError`, **or** its text contains any of `429`, `503`, `500`,
  `RESOURCE_EXHAUSTED`, `UNAVAILABLE`, `overloaded` (case-insensitive). Put the rule in one
  function, `is_transient(exc)`, with a unit test per case, including a `BadRequestError` whose
  message carries `"code": 429`.
- `_RETRY_ATTEMPTS = 6`. Wait = exponential backoff (2, 4, 8, 16, 32 s) **with random jitter
  (±25 %)**, or the provider's own retry hint if longer, capped at `_MAX_RATE_LIMIT_WAIT` (90 s).
  Update `call_budget()` to match. Timeouts stay non-retried (comment in the code explains why).
- Bump the package's patch version and add a CHANGELOG line (publishing is a separate step; the
  app uses the workspace copy).

### 2. One chunk at a time per run (backend)

The coordinator dispatches **only the first chunk**. When a chunk finishes (in `_run_chunk`, after
its progress commit), it dispatches the next unscreened chunk for the same run, if the run is
still `running`. So at most `LLM_CONCURRENCY` calls are in flight per run. The watchdog keeps
working (a run with no chunk in flight and unscreened articles is re-dispatched, as today; with
fix/screening-runs it sees scheduled retries). Resume after pause restarts the chain.
Test: three chunks' worth of articles → `screen_chunk.delay` called once by the coordinator, then
once per finished chunk.

### 3. One automatic second pass for transient failures (backend)

When a run reaches the end with error tombstones whose reasoning matches `is_transient`, and it
has not done its automatic pass yet (new boolean `screening_runs.auto_retry_done`, migration with
a new revision id after the current single head), it waits 120 s (`apply_async(countdown=120)`),
deletes those tombstones, adjusts the counters and screens them again **in the same run** (reuse
the retry-failed code from fix/screening-runs; no new run). It then finishes normally. Errors left
after that show as today, with **Retry failed**.
The Screen abstracts page shows, while the pass is pending: "Some articles failed because the AI
service was busy. Trying them again in a moment." (instead of the error banner).

### 4. Repeatable answers where the provider allows it (package)

- OpenAI, Azure OpenAI and Ollama: send `temperature=0` and a fixed `seed` (42).
- **Gemini 3.x: keep the default temperature (1.0).** Google's Gemini 3 developer guide strongly
  recommends 1.0 and warns that lower values can cause looping and degraded output. Send the fixed
  `seed` only (litellm passes it as `generationConfig.seed`; assert it is in the kwargs in a test).
  Older Gemini models (1.5, 2.x): `temperature=0` + seed.
- Record the settings used: add `temperature` and `seed` (nullable) to the screening result row
  via the existing `model_used` / prompt-version metadata path, or a small JSON column if there is
  none (migration, additive). Show them in the article panel line that already reads
  "gemini-3.5-flash-lite · prompt v1 · criteria v1 recorded".

### 5. The benchmark uses exactly the same path

`services/benchmarks.py` must screen through the same `Screener` settings (retry rule,
concurrency, temperature/seed) as a review, so the two can be compared. If it already does, add a
test that pins it.

## Tests

- package: `is_transient` cases; 6 attempts with backoff (sleeper seam, no real waits); kwargs per
  provider (temperature/seed rules above).
- backend: chained chunk dispatch; automatic pass runs once, in the same run, and only for
  transient errors; no new `ScreeningRun` rows; counters stay ≤ total.
- `uv run pytest` for the package and the backend; ruff on changed files.

## How to test on the preview

1. Sample review → **Start over** → Screen the 150 abstracts.
2. Expect few or no errors. If Gemini is busy you see "Trying them again in a moment", then the
   run finishes on its own.
3. Run the Wilson benchmark; its numbers should be close to **Check against my labels** on the
   sample review (not identical on Gemini 3, which keeps some randomness by design).
