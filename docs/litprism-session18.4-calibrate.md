# LitPrism — Session 18.4: Calibrate on a sample
> Reference document for Claude Code. Do not modify.
> Covers: backend + frontend
> Prereq: Session 18.3 merged.
> Branch: `feat/calibrate`
> Next: Session 18.5 (spot-check)

---

## Why
Review teams pilot-screen a sample, compare decisions (Cohen's kappa) and sharpen criteria
before screening everything. LitPrism's preview endpoint already screens ≤10 articles without
writing results; calibration builds on it and **saves** the comparison.

## Backend
- Tables: `calibration_rounds` (`id`, `project_id`, `criteria_id`, `created_by`, `created_at`,
  `sample_size`, `status: open|complete`) and `calibration_items` (`id`, `round_id`, `article_id`,
  `user_decision` nullable, `model_decision`, `model_confidence`, `model_reasoning`,
  `criteria_hits` JSON, `decided_at`).
- `POST /projects/{id}/calibration` (member-only, costs credits like preview when 16.3 exists):
  draws N (default 10, max 20) random articles with abstracts not in a previous round, runs the
  existing preview screening, stores items. Response **hides** model fields until the user has
  decided that item.
- `POST /projects/{id}/calibration/{round_id}/items/{item_id}` `{decision}` → returns the item
  with model fields revealed.
- `GET /projects/{id}/calibration/{round_id}` → items + summary once all decided: agreement
  count, Cohen's kappa (include vs not-include; uncertain counts as include), and
  `disagreement_criteria`: criteria ids most often unmet/unclear in disagreeing items.
- `GET /projects/{id}/calibration` → rounds list. Activity events for start and complete.

## Frontend — board "Calibrate on a sample"
- Route `/projects/:id/calibrate`, linked from the criteria page card, the empty Screen state and
  the search-finished card ("Calibrate criteria").
- Table rows: article, your call (Include / Exclude / Unsure segmented control), model column
  shows "Hidden until you decide" then badge + confidence, match column (✓ Agree / ⚠ Differs).
- Summary stats when complete: Agreement, Cohen's kappa (with a plain-words band: <0.4 poor,
  0.4–0.6 moderate, 0.6–0.8 good, >0.8 very good), Disagreements. Warning `Banner` naming the
  criterion behind most disagreements with "Edit I3" → criteria page.
- Actions: "Draw 10 new articles", "Save criteria as vN+1 and re-calibrate", primary
  "Looks right: screen all N".
- Workflow: calibrating is part of "Screen abstracts"; the step detail reads "Calibrated · κ 0.62"
  until the first run.

## Tests
Model fields hidden before decision; kappa maths (known 2×2 tables); no article reused across
rounds; guest blocked (403); stranger 404.

## How to test on the preview
From Criteria → "Calibrate on 10 articles": decide each article before seeing the model; at the
end see agreement, kappa and which criterion caused disagreements; edit it and re-calibrate.
