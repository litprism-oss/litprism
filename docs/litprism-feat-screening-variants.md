# LitPrism — Feature: compare screening strategies on the benchmarks

> Reference document for Claude Code. Do not modify.
> Covers: `packages/litprism-screen/` and `apps/litprism-app/backend/` and `frontend/`
> Prereq: `fix/screening-reliability` built on `feat/ui-redesign`.
> Branch: `feat/screening-variants` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Why

Decision from the developer (2026-12-29): measure ways to make abstract screening more accurate
before changing how reviews screen. Published work points to ensembles / voting, reasoning with a
few worked examples, one question per criterion, and stronger models (see "Evidence"). An agent
loop (ReAct) is **out of scope**: at the abstract stage all the information is in the prompt.

This session builds the **comparison**, not a new default. Reviews keep screening exactly as they
do now. The developer runs the comparison and picks the winner; adopting it is a later session.

## Strategies (package: `litprism.screen.strategies`)

One interface: `async screen(articles, criteria, *, config) -> list[ScreeningResult]` plus
`calls_per_record` (for cost estimates). Every strategy returns the existing `ScreeningResult`
(decision include / exclude / uncertain, confidence, reasoning, grounded quotes), so scoring and
the UI need no special cases. Records without an abstract stay `uncertain` without a call, in all
strategies (today's rule).

1. `baseline`: today's prompt (`PROMPT_VERSION = "1"`), one call.
2. `two-pass`: the baseline prompt twice with different seeds. Same decision → that decision.
   Different → `uncertain` (keeps the record for a person), reasoning names both answers.
3. `per-criterion`: new prompt version `"2-criteria"`, one call that answers **each** inclusion
   and exclusion criterion separately as `met` / `not_met` / `unclear`, each with a supporting
   quote (or none). Code combines them, not the model:
   - any exclusion criterion `met` with a quote, or any inclusion criterion `not_met` with a quote
     → `exclude`;
   - all inclusion `met` and no exclusion `met` → `include`;
   - otherwise → `uncertain`.
   The quotes go through the existing grounding check; an ungrounded quote counts as `unclear`.
4. `few-shot`: the baseline prompt plus up to 6 labelled examples (3 included, 3 excluded, title +
   abstract + the decision) from the **same dataset**, chosen with a fixed seed. Those records are
   **left out of the scoring** of that run (the report says how many). This mirrors using a
   review's own Calibrate decisions later.
5. Model choice is orthogonal: every strategy runs with the model given in the run settings
   (default = `LLM_MODEL`). No model names are hard-coded beyond today's default.

All strategies use the retry, concurrency and seed rules from `fix/screening-reliability`.
Unit tests: each strategy with a fake LLM (canned JSON), including the combination rules of
`two-pass` and `per-criterion`, and the few-shot hold-out.

## Benchmark runs (backend)

- `benchmark_runs` gains `strategy` (str, default `baseline`), `model` (str), `calls` (int),
  `input_tokens`, `output_tokens` (int, nullable), `duration_seconds` (float, nullable),
  `excluded_from_scoring` (int, default 0). Migration: new revision id after the single head.
- `POST /benchmarks/{slug}/run` body `{strategy = "baseline", model = null}`; unknown strategy →
  422. Still `Member` only. Response includes `estimated_calls` (records with an abstract ×
  `calls_per_record`) so the UI can show it before starting.
- Metrics (existing `score()`), per run: recall, precision, work saved, errors, plus the new
  fields. Recall/precision exclude errored records as today, and the report shows errors.
- `GET /benchmarks/compare` returns, per dataset × strategy × model, the **latest completed**
  run's metrics. Pure read; no LLM calls.
- `.github/workflows/benchmark.yml` (manual): new inputs `strategies` (comma list, default all)
  and `model`; runs every dataset × strategy and uploads a Markdown report (the compare table)
  as an artifact. It needs the LLM key secrets it already uses; nothing new.

## Benchmarks page (frontend)

- Each dataset card gets a **Strategy** select (with one plain sentence per strategy) and an
  optional **Model** field, and the button shows the cost before starting: "About 220 AI calls".
- A **Compare** section: one table per dataset, rows = strategy (+ model), columns = Recall,
  Precision, Work saved, Errors, AI calls, Time. The best recall with work saved ≥ 30 % is marked
  "Best balance"; nothing is auto-adopted. Plain-words caption: "Recall matters most: a missed
  study cannot be found again later."
- Uses the existing api.ts / hooks / types rules.

## Out of scope

- Changing how reviews screen, or the default prompt.
- Agent / tool-use loops; full-text strategies.
- Running the comparison: the autopilot never calls a real LLM. The developer starts it.

## Evidence (for the PR description)

- LLM ensembles for abstract screening (JAMIA 2025): https://academic.oup.com/jamia/article/32/5/893/8090299
- Two-model ensemble, near-perfect sensitivity on 16 Cochrane reviews (medRxiv preprint):
  https://www.medrxiv.org/content/10.1101/2025.11.03.25339455v1.full
- Prompting strategies across six LLMs; CoT + few-shot best balance, self-reflection worse
  (arXiv 2510.16091): https://arxiv.org/pdf/2510.16091v1
- One question per criterion (JAMIA 2024): https://academic.oup.com/jamia/article/31/9/1939/7718667

## Tests

Package and backend as above; `test_migrations.py` passes; frontend build, lint, Vitest (compare
table "Best balance" rule).

## How to test on the preview

1. Benchmarks → Wilson disease → Strategy **per-criterion** → note the call estimate → Run.
2. Repeat for **baseline** and **two-pass**. The Compare table fills in, one row per strategy.
3. Optional: Actions → Benchmark → strategies "baseline,two-pass,per-criterion,few-shot" for all
   four datasets; download the report.
