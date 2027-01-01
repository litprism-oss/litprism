# LitPrism — Feature: benchmark runs with reworded criteria

> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/backend/`, `frontend/`, `packages/litprism-screen/` (CLI only)
> Prereq: `feat/criteria-check` built on `feat/ui-redesign`.
> Branch: `feat/benchmark-criteria` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Why

Wilson disease benchmark, flash-lite baseline repeated 3 times (2027-01-01): recall 83.9 %
(79.3–89.7). The same 5 included studies are missed in **every** pass. All are cohort studies
comparing treatments, judged to have "no control group". The criteria check
(`POST /benchmarks/{slug}/criteria-check`) flags I3 and I4 as ambiguous, but a benchmark run
always uses the dataset's published criteria, so nobody can measure whether a rewrite helps.

This feature lets a benchmark run use **reworded criteria** (a "variant") and shows the result
next to the original in Compare. The dataset's labels never change; only the wording the AI
screens with does.

## Data

- `benchmark_runs.criteria` — JSON, nullable: `{"inclusion": [...], "exclusion": [...]}`.
  Null means the dataset's published criteria (every existing run).
- `benchmark_runs.criteria_label` — String(80), nullable: a short name for the variant,
  e.g. "I3 includes treatment cohorts". Null when `criteria` is null.
- One Alembic migration adds both columns. No backfill.

## Backend

- `BenchmarkRunIn` gains `criteria: BenchmarkCriteriaIn | None = None` and
  `criteria_label: str | None` (max 80).
  - `BenchmarkCriteriaIn`: `inclusion: list[str]`, `exclusion: list[str]`; each list 0–30 items,
    each item 1–1000 chars after strip; at least one inclusion item. 422 otherwise.
  - When `criteria` is given and `criteria_label` is empty, the label defaults to
    "Reworded criteria".
  - When `criteria` equals the dataset's criteria exactly (after strip), store null for both:
    it is the published wording.
- `tasks/benchmark.py` (live) and the benchmark path in `tasks/batch.py` (batch): build the
  screen `Criteria` from `run.criteria` when set, else `ds.criteria`. Every pass of a repeated
  run uses the same wording. Nothing else changes (scoring, pacing, pause, repeats).
- `BenchmarkRunOut` and `BenchmarkCompareRow` gain `criteria_label: str | None` and
  `criteria: dict | None` (the wording used, null = published).
- `GET /benchmarks/compare`: the "latest run per key" key adds `criteria_label`, so the
  published wording and each variant get their own row. Two variants with the same label
  count as the same row (the latest wins).
- `POST /benchmarks/{slug}/criteria-check` gains an optional body
  `{inclusion, exclusion}` (same validation) to check a variant instead of the published
  criteria. No body = as today.
- The "one run at a time" rule, auth and stale handling are unchanged.

## Frontend

- Benchmarks card → "Source and criteria" section gets **"Try reworded criteria"**. It opens
  an editor prefilled with the published criteria: one textarea per criterion (add / remove
  rows), a **Label** field, and **Check these criteria** (calls the check with the edited
  wording and shows `CriteriaCheckCards`). **Use this wording** on a check option replaces that
  criterion's text in the editor (not saved anywhere else).
- The run form then shows "Criteria: Published / <label>" (a select listing Published and the
  current editor variant). The run request sends `criteria` and `criteria_label` when a
  variant is chosen. The cost line is unchanged.
- The editor content is kept per dataset in the Zustand store (survives navigation, not reload).
- Compare table: a **Criteria** column ("Published" or the label); hovering the label shows the
  changed criteria, with changed lines marked (diff against the published wording). Filter
  chip "Variants only".
- Run detail: when a variant was used, a "Criteria used" block with the same diff.
- Types in `types.ts` mirror the schemas; calls via `api.ts`; hooks in `useBenchmarks`.

## CLI and workflow

- `litprism.screen.compare`: `--criteria-file path.json` (same shape) and `--criteria-label`;
  the Markdown report names the wording used. `benchmark.yml`: optional input
  `criteria_json` (the JSON text) and `criteria_label`.

## Tests

- Backend: run with a variant → the fake LLM receives the variant's wording (both live and
  batch); run without → published wording; variant equal to published → stored as null;
  validation 422s (empty inclusion, too long, too many); compare gives separate rows for
  published and variant; criteria-check with a body checks the body; migration test.
- CLI: `--criteria-file` loads and is passed through.
- Frontend: build, lint, Vitest (editor prefill, "Use this wording" replaces one row, the diff
  marks changed lines, the request carries criteria only when a variant is chosen).

## How to test on the preview

1. Benchmarks → Wilson disease → Source and criteria → **Try reworded criteria**. Replace I3
   with: "The study compares patients on the study drug with patients on placebo, no
   treatment or a different treatment, including retrospective cohorts where groups of
   patients received different treatments." Label: "I3 includes treatment cohorts".
2. **Check these criteria**: the I3 ambiguity should be gone or milder.
3. Run: Baseline, default model, Criteria "I3 includes treatment cohorts", Repeat 3.
4. Compare shows two Wilson baseline rows, Published and the variant, each with
   "mean (min–max)" recall. Hover the label to see the changed I3.
