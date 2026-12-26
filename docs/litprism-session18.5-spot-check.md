# LitPrism — Session 18.5: Spot-check of model exclusions
> Reference document for Claude Code. Do not modify.
> Covers: backend + frontend
> Prereq: Session 18.4 merged.
> Branch: `feat/spot-check`
> Next: Session 18.6 (reporting)

---

## Why
Systematic reviews use two independent reviewers. With the model as reviewer 1, a human should
at least verify a **random sample of what the model excluded**, and the review should report it.

## Backend
- `screening_runs.spotcheck_rate` (float, nullable) and `spotcheck_min` (int, nullable), set from
  the run request. Defaults by review type: systematic 10 % min 50; scoping 5 % min 25; rapid /
  literature / state_of_art off. User can change it in setup.
- `screening_results.spotcheck` (bool, default false) and `spotcheck_verdict`
  (`confirmed` | `overturned` | null). When a run completes, select the sample **randomly** (seeded
  by run id, so it is reproducible) among that run's model `exclude` results and set `spotcheck`.
- Verdict: `POST /projects/{id}/screening/{article_id}/spotcheck` `{verdict, decision?, note?}` —
  `overturned` also applies a normal override (reuses the override code path and its activity
  event). Results list accepts `spotcheck=pending|done`.
- `GET /projects/{id}/screening/spotcheck-summary` → sample size, checked, confirmed, overturned,
  and `estimated_miss_rate` (overturned / checked, with a 95 % Wilson interval).
- If the overturn rate is ≥ 5 % on ≥ 20 checked, the summary returns `advice:
  "expand_sample"` — the UI suggests checking more.

## Frontend
- Setup: "Human spot-check" select (Off / 5 % / 10 % at least 50 / 20 %), with the recommended
  option labelled per review type.
- Results: **Spot-check** tab "12 / 50"; each item shows the model's exclusion evidence and two
  actions: "Confirm exclude" / "Should be included" (+ note). Progress chip in the tab.
- Overview "Your share of the work" card with spot-check progress.
- PRISMA page checklist item "Spot-check of excludes done (50 of 50)"; the advice banner.

## Tests
Sample size rules and reproducibility; only model excludes sampled; overturn applies override and
event; Wilson interval values; advice threshold.

## How to test on the preview
Run screening with spot-check 10 %: after it completes a Spot-check tab appears; confirm a few,
overturn one → it moves to Include and shows in Activity log.
