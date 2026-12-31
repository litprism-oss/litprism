# LitPrism — Fix: longer time limit for thinking models, and repeated benchmark runs

> Reference document for Claude Code. Do not modify.
> Covers: `packages/litprism-screen/`, `apps/litprism-app/backend/`, `frontend/`,
> `.github/workflows/benchmark.yml`
> Prereq: `fix/rate-pacing` built on `feat/ui-redesign`.
> Branch: `fix/model-timeouts-repeats` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Findings (2026-12-31, Wilson disease benchmarks)

1. `gemma-4-31b-it` baseline: **91 of 110 calls failed**. Measured on the server: Gemma writes
   1,100–1,800 output tokens (it reasons first) and takes 40–67 s per call, and Google often
   returns `503 This model is currently experiencing high demand`. `_get_timeout()` gives every
   non-Ollama call **60 s** and a timeout is never retried, so many calls died at 60 s; 503s
   that persisted past 6 tries also became errors.
2. The same model and strategy gave **82.8 % recall on one run and 72.0 % on the next**
   (Gemini 3 runs at temperature 1.0 and Gemini takes no seed). One run per strategy cannot
   tell strategies apart.

## Part A: time limits (package)

- `_get_timeout(config)`: from env `LLM_TIMEOUT_LIMITS` (JSON object, model → seconds) if the
  model is listed, else `LLM_TIMEOUT` (one number), else the default: **180 s** for models
  whose name starts with `gemma-` or contains `-pro` (they reason at length), **90 s** for
  other Gemini models, 60 s for OpenAI/Azure, the existing `OLLAMA_TIMEOUT` for Ollama.
- A timeout is retried **once** (one more attempt with the same limit), then becomes an
  error as today. Update the comment that says timeouts are never retried.
- The outer safety-net budget (`budget = …`) uses the new limits.
- `make-env.sh` / `deploy-server.yml`: pass `LLM_TIMEOUT` and `LLM_TIMEOUT_LIMITS` from
  GitHub variables (optional); document in `DEPLOY.md`.
- Unit tests: defaults per model family; env overrides; one timeout then success → result;
  two timeouts → error; 503 handling unchanged.

## Part B: repeated runs (benchmarks)

- `POST /benchmarks/{slug}/run` gains `repeats: int = 1` (1–5). The run screens the dataset
  `repeats` times with the same settings, one pass after another, in the same task (paced and
  paused like any run). `estimated_calls` and `expected_minutes` multiply by `repeats`.
- `benchmark_runs` gains `repeats` (int, default 1) and `repeat_metrics` (JSON list of the
  per-pass metrics). `metrics` holds the **mean** of the passes, plus `recall_min`,
  `recall_max` (and the same for precision and work saved). Migration only adds.
- `GET /benchmarks/compare`: rows carry `repeats` and the min/max; when a strategy has several
  completed runs, the latest is shown as today.
- **Records missed in some passes but not others** are listed separately in the run detail
  ("Missed in 2 of 3 passes"); this shows where the model is unstable.
- `litprism.screen.compare` CLI and `benchmark.yml`: `--repeats` / input `repeats`
  (default 1); the Markdown report shows "mean (min–max)".

## Frontend

- Benchmarks card: **Repeat** select (1, 3, 5) with "Repeating shows how much results vary
  between runs. 3 is a good default for comparing strategies." The cost line multiplies.
- Compare table: "82.8 % (72.0–85.1)" when repeats > 1; a small "1 run" note otherwise.
  "Best balance" uses the **minimum** recall across passes (be conservative), and the caption
  says so.
- Run detail: per-pass table and the "missed in some passes" list.

## Tests

Package and backend as above (fake LLM; 3 repeats → 3 per-pass metrics, mean/min/max right;
compare row; migration test); CLI `--repeats`; frontend build, lint, Vitest (range format,
Best balance on min recall).

## How to test on the preview

1. Benchmarks → Wilson disease → Baseline → Model `gemma-4-31b-it` → Run. Far fewer errors than
   91 (some 503s may remain on busy days).
2. Baseline, default model, **Repeat 3** → Run. The Compare row shows recall as "mean (min–max)".
