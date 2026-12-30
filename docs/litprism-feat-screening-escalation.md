# LitPrism — Feature: send unsure records to a stronger model (escalation)

> Reference document for Claude Code. Do not modify.
> Covers: `packages/litprism-screen/` and `apps/litprism-app/backend/` and `frontend/`
> Prereq: `feat/screening-variants` built on `feat/ui-redesign`.
> Branch: `feat/screening-escalation` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Why

Decision from the developer (2026-12-30): a cheap model (default `gemini-3.5-flash-lite`) screens
every record; only the records it is unsure about are asked again with a stronger model. Cost stays
close to the cheap model's, accuracy should get close to the strong model's. Like the other
strategies, this is measured on the benchmarks first; reviews keep screening as they do now.

## Strategies (package: `litprism.screen.strategies`)

Two new strategies on the existing interface (`screen(...)`, `calls_per_record`):

1. `escalate`: the `baseline` call with the run's model. The record goes to the **escalation
   model** (same baseline prompt) when the first answer is
   - `uncertain` (and the record has an abstract), or
   - `exclude` with confidence < 0.6 (a wrong exclude is the costly mistake: recall).
   The escalation model's answer is the final result. `include` answers are never escalated (a
   person reads them anyway).
2. `two-pass-escalate`: `two-pass` with the run's model; records whose two answers disagree, or
   that the escalation rule above catches, go to the escalation model once.

Rules for both:
- Records without an abstract stay `uncertain` without a call (today's rule).
- A first-pass `error` stays an error (normal retries apply; no escalation of errors).
- The escalation call runs right after the first answer for that record, inside the same
  semaphore rules (`fix/screening-reliability`), so no second phase is needed.
- The final `ScreeningResult`: `model_used` = `"<first> → <escalation>"`; reasoning starts with
  "Checked again by <escalation model> (first answer: <decision>, confidence <x>)."; quotes and
  grounding from the escalation answer. Add `escalated: bool = False` to `ScreeningResult`.
- The escalation model goes through the same provider config as the run model (`GeminiConfig`
  etc.; a `gemini-…` name uses the Gemini key). It must differ from the run model.
- Expose the threshold as a module constant `ESCALATE_EXCLUDE_BELOW = 0.6`.

Unit tests with a fake LLM: uncertain → escalated; low-confidence exclude → escalated;
confident exclude and every include → not escalated; no abstract → no call; disagreement in
`two-pass-escalate` → escalated; error → not escalated; `model_used` and reasoning text.

## Benchmark runs (backend)

- `benchmark_runs` gains `escalation_model` (str, nullable) and `escalated` (int, nullable).
  Migration: new revision id after the single head (check `test_migrations.py`).
- `POST /benchmarks/{slug}/run` body gains `escalation_model` (str | null). For the two new
  strategies it is required, unless env `LLM_ESCALATION_MODEL` is set (then that is the default);
  missing or equal to the run model → 422 with a plain message. Ignored by other strategies.
- `estimated_calls` for escalation strategies = first-pass calls; the response adds
  `escalation_note`: "plus one stronger-model call per unsure record (often 10–30 %)".
- `GET /benchmarks/compare` groups by dataset × strategy × model × escalation model and returns
  `escalated` (count and share of records with an abstract).
- `make-env.sh` and `deploy-server.yml`: pass `LLM_ESCALATION_MODEL` from a GitHub **variable**
  of the same name (optional, empty = not set).

## Benchmarks page (frontend)

- Strategy select gets "Escalate: ask a stronger model about unsure records" and "Two-pass +
  escalate". Choosing either shows a **Stronger model** field (prefilled with the server default
  if any) and the cost line "About 110 AI calls, plus one stronger-model call per unsure record".
- Compare table: row label `Escalate · <model> → <escalation model>`; new column **Sent to
  stronger model** (e.g. "18 (16 %)"; "—" for other strategies). "Best balance" rule unchanged.
- api.ts / hooks / types rules as usual.

## Out of scope

- Using escalation in reviews (a later session once the developer picks a winner).
- Batch mode for escalation runs (they need two rounds; `feat/batch-screening` keeps them live).
- Hard-coding model names beyond today's default. The autopilot never calls a real LLM.

## Tests

Package and backend as above; `test_migrations.py`; frontend build, lint, Vitest (Stronger
model field appears only for escalation strategies; compare row label).

## How to test on the preview

1. Benchmarks → Wilson disease → Strategy **Escalate** → Stronger model: a Gemini model your key
   can use (e.g. a Flash or Pro model listed in Google AI Studio) → note the cost line → Run.
2. When it finishes, the Compare table shows a new row with "Sent to stronger model".
3. Compare its recall and work saved with the Baseline row.
