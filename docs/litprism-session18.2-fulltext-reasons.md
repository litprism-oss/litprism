# LitPrism — Session 18.2: Full-text exclusion reasons + "not retrievable"
> Reference document for Claude Code. Do not modify.
> Covers: backend + frontend
> Prereq: Session 18.1 merged.
> Branch: `feat/fulltext-reasons`
> Next: Session 18.3 (upload source details)

---

## Why
PRISMA 2020 reports full-text exclusions **with a reason each** and counts reports that could not
be retrieved. LitPrism records neither.

## Backend
- `screening_results.exclusion_reason` (str, nullable). Allowed values in `enums.py`
  `ExclusionReason`: `wrong_population`, `wrong_intervention`, `wrong_comparator`,
  `wrong_outcome`, `wrong_study_design`, `wrong_publication_type`, `duplicate_report`,
  `not_in_language`, `other` (+ free-text note when `other`).
- Model suggestion: the screener already returns `criteria_hits`; derive a **suggested** reason
  from the first unmet criterion's mapping (criterion → reason chosen by the user in the criteria
  editor is out of scope; use a keyword map over the criterion text: population/patients →
  population, comparator/placebo/control → comparator, outcome → outcome, design/RCT/trial →
  study design, abstract/editorial/letter → publication type; else `other`). Store as
  `detail.suggested_reason` on the result; never auto-fill the human field.
- `HumanOverrideRequest` gains `exclusion_reason: ExclusionReason | None`. **422** when the stage
  is `fulltext`, the final decision is `exclude` and no reason is given.
- Article-level `fulltext_status = "not_retrievable"` with `PATCH /projects/{id}/fulltext/{article_id}`
  body `{status: "not_retrievable" | "pending"}` (member-only not required: no cost). Writes an
  activity event.
- `PRISMAFlowCountsOut` gains `reports_sought`, `reports_not_retrieved`,
  `fulltext_excluded_by_reason: dict[str, int]`. Update the PRISMA-S/flow `.docx` export to list
  the reasons.

## Frontend
- Full-text screening view: when Exclude is chosen, a required "Reason for excluding" select
  (prefilled with the model's suggested reason, marked "suggested") + note; Save disabled until a
  reason is chosen. Side card "Exclusion reasons so far" with counts.
- Retrieval table: "Not retrievable" / "Undo" actions; the Not retrievable tab.
- PRISMA page: "Reports not retrieved (n)" and "Reports excluded (n)" with reason breakdown.

## Tests
422 without a reason; reason counts in prisma-counts; not-retrievable counted and excluded from
"assessed"; suggested reason mapping cases; docx contains reasons.

## How to test on the preview
Exclude a full-text article: you must pick a reason (prefilled suggestion). Mark one article not
retrievable. PRISMA shows both numbers and the reasons list.
