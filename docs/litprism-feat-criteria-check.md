# LitPrism — Feature: criteria check (find ambiguous criteria before screening)

> Reference document for Claude Code. Do not modify.
> Covers: `packages/litprism-screen/`, `apps/litprism-app/backend/`, `frontend/`
> Prereq: `fix/model-timeouts-repeats` built on `feat/ui-redesign`.
> Branch: `feat/criteria-check` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Why

Wilson disease benchmark (2026-12-30/31): the default model missed 5–11 of 25–29 relevant
studies, nearly all **confident excludes** of cohort studies that compare treatments, with
reasoning like "lacks a control group … a cohort study rather than a controlled study". The
criteria say "Prospective or retrospective controlled study (randomised or non-randomised
trial, or comparative observational study)": the model reads "comparative observational
study" narrowly. The weakness is an **ambiguous criterion**, which a better model or the
escalation rule (it only sends unsure records) does not fix. Decision from the developer
(2026-12-31): before screening, the app should point out such criteria and help the person
clarify them.

## Package: `litprism.screen.criteria_check`

`async check_criteria(config, criteria, samples=None) -> CriteriaCheck`: one LLM call (JSON)
that reviews the inclusion and exclusion criteria and returns, per issue:
- `criterion` (the exact text), `kind`: `ambiguous` | `overlapping` | `contradictory` |
  `not_checkable_from_abstract` | `missing_definition`;
- `question`: a plain question for the person ("Does a single cohort that compares patients on
  zinc with patients on penicillamine count as a comparative observational study?");
- `options`: 2–3 short answers, each with `rewrite` (the criterion rewritten to say that
  answer clearly), e.g. "Yes, count it" → "…or a comparative observational study, including a
  single cohort that compares two or more treatments";
- `severity`: `high` (likely to change decisions) | `low`.

Optional `samples` (up to 5 titles + abstracts from the review): the prompt asks how each
issue would play out on them, to make the questions concrete. Max 6 issues, high first; none
is a valid answer. Prompt version recorded. Unit tests with a fake LLM (parsing, ordering,
empty result, malformed reply retried once like screening).

## Backend

- `POST /projects/{id}/criteria/check` (Member): runs on the **active** criteria (and 5
  random records with an abstract from the review, if any), returns the issues. Stored as
  `criteria_checks` rows (`id`, `project_id`, `criteria_id`, `issues` JSON, `model_used`,
  `created_at`) so the result survives a reload; `GET /projects/{id}/criteria/check` returns
  the latest for the active criteria (or 404). Migration only adds. Auth test updated.
- Applying an answer is just a normal criteria edit: the frontend sends the rewritten criteria
  through the existing `POST /criteria` (versioned; screening results become stale as today).
- Counts as one AI call: paced, daily-limit aware (a `DailyQuotaExceeded` → 429 with the
  plain message "The AI's daily limit is reached; try again after 09:00.").
- Benchmarks: `POST /benchmarks/{slug}/criteria-check` runs the same check on a dataset's
  criteria and returns the issues (no storage), so the developer can see what it finds for
  Wilson disease. Applying rewrites to benchmarks is **out of scope** (their criteria are the
  published ones).

## Frontend

- Criteria page: a **Check criteria** button near the criteria list ("Find unclear criteria
  before screening; one AI call"). Results as a list of cards: the criterion quoted, the
  question, the options as buttons; choosing one shows the rewritten criterion as a diff
  (old → new) and **Use this wording** saves it as a new criteria version. "Keep as is"
  dismisses the card (stored client-side for that check).
- Before the first screening run of a review, if no check exists for the active criteria, the
  start dialog shows a gentle hint: "Check your criteria for unclear wording first? It often
  prevents missed studies." with **Check now** / **Skip**. Never blocking.
- Benchmarks card: a small "Check these criteria" link that shows the issues read-only.
- Plain words throughout; api.ts / hooks / types as usual.

## Out of scope

- Automatic rewriting without the person choosing; changing benchmark criteria.
- The autopilot never calls a real LLM.

## Tests

Package and backend as above (fake LLM); routes and ownership; stored check returned for the
active criteria only (a new criteria version → none); frontend build, lint, Vitest (option →
diff → saves via POST /criteria; hint shown only without a check).

## How to test on the preview

1. Open the sample review → Criteria → **Check criteria**. A few cards appear with questions.
2. Choose an answer → the diff shows → **Use this wording** → a new criteria version exists.
3. Benchmarks → Wilson disease → "Check these criteria": it should ask about
   "comparative observational study" (single cohorts comparing treatments).
