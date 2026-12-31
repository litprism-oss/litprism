# LitPrism — Fix: pace AI calls under the per-minute limit

> Reference document for Claude Code. Do not modify.
> Covers: `packages/litprism-screen/`, `apps/litprism-app/backend/`, `server/make-env.sh`,
> `deploy-server.yml`, `frontend/`
> Prereq: `fix/slow-model-runs` built on `feat/ui-redesign`.
> Branch: `fix/rate-pacing` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Problem (2026-12-30)

Gemini's free tier limits **requests per minute** per model (the developer hit it on
`gemini-3.5-flash-lite`). The app sends up to 3 calls at a time; a flash-lite call takes ~2 s, so
it can send 60–90 requests a minute, gets 429s, waits and retries (up to 6 tries). That wastes
attempts, makes run times unpredictable, sometimes leaves records as errors, and a review and a
benchmark running together share the same per-minute allowance without knowing it.

## Fix: a per-model requests-per-minute pacer

**Package (`litprism.screen.llm`)**
- A pacing hook: `set_rate_limiter(limiter)` where `limiter` has
  `async acquire(model: str) -> None`. `_call_with_retry` awaits `acquire(<model name sent>)`
  before **every** attempt (first call and retries).
- Default (no hook installed, e.g. the CLI): an in-process limiter (sliding window per model),
  so `litprism.screen.compare` on a laptop is paced too.
- `rpm_for(model) -> int | None`: from env `LLM_RPM_LIMITS` (JSON object, model → RPM, e.g.
  `{"gemini-3.5-flash-lite": 15, "gemma-4-31b-it": 30}`), else `LLM_RPM` (one number for every
  model), else a default: **10 for Gemini/Gemma models** (provider `gemini`), none (unpaced)
  for openai / azure / ollama. `0` or missing = unpaced.
- Unit tests with a fake clock: 25 calls at RPM 10 take ≥ 2 windows; retries also acquire;
  different models don't block each other; unpaced models never wait.

**Backend**
- A Redis limiter (`services/rate_limit.py`) installed at worker start (Celery
  `worker_process_init`) and in the API process: one shared sliding window per model across all
  worker processes, key `llm_rpm:<model>`, so reviews, benchmarks, the automatic second pass and
  escalation calls all share one budget. Use an atomic Lua script or `ZADD`/`ZREMRANGEBYSCORE`
  in a transaction; never busy-loop (sleep until the next slot, with a small jitter).
- If Redis is unreachable, fall back to the in-process limiter (log once).
- `make-env.sh` / `deploy-server.yml`: pass `LLM_RPM` and `LLM_RPM_LIMITS` from GitHub
  variables (optional). Document them in `apps/litprism-app/DEPLOY.md`, with the note: "Look up
  your key's per-minute limits in Google AI Studio → Rate limits and set slightly below them."
- The per-minute 429 retry stays as a safety net; daily-limit handling (`fix/daily-quota`) is
  unchanged.
- Run-start responses (screening and benchmark) add `expected_minutes` = estimated calls ÷ RPM
  of the model (null when unpaced).

**Frontend**
- Before starting: "About 110 AI calls · about 11 minutes at this model's limit of 10 per
  minute." (only when `expected_minutes` is known).
- "Running now" and the run pages use the paced rate for "about N min left" when known.

## Out of scope

- Reading limits from Google automatically (no API for it on the free tier).
- Tokens-per-minute pacing (screening prompts are small; revisit for full text).

## Tests

Package and backend as above (Redis limiter with fakeredis or a mocked client: two workers share
one window); `test_migrations.py` unaffected; frontend build, lint, Vitest (time estimate text).

## How to test on the preview

1. Benchmarks → Wilson disease → Baseline: the button area shows "about 11 minutes".
2. Run it; the worker log shows few or no 429s, and it finishes close to that time.
3. Start a review screening at the same time: both slow down together instead of failing.
