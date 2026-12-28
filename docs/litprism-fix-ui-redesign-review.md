# LitPrism — Fix: review findings on the UI redesign (PR #105)

> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/backend/` and `apps/litprism-app/frontend/`
> Prereq: Sessions 17.2–18.6 built on `feat/ui-redesign`. Read `docs/litprism-ui-redesign.md`.
> Branch: `fix/ui-redesign-review` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## What this fixes

A code review of PR #105 (`feat/ui-redesign` → `dev`) found nine bugs and one rule break. Fix
all ten in this one branch, **each with a test that fails before the fix** (backend: pytest;
frontend: Vitest for logic in `src/lib/` or hooks). One commit per numbered item.

## Decision from the developer (2026-12-27): what goes to full-text screening

**Every article that passes title/abstract screening goes to full text: its effective abstract
decision under the active criteria is `include` or `uncertain`** (standard PRISMA 2020 /
Cochrane). Effective = `human_decision` when `human_override` is true, else `decision`. Today the
backend sends only raw `uncertain` articles, and the new UI assumes `include`. Make one rule and
use it everywhere.

---

## 1. One full-text eligibility rule (backend + frontend)

Add one query helper in `services/screening.py`, e.g. `fulltext_candidates_stmt(project_id,
criteria_id)`, returning the articles whose **abstract-stage** result under `criteria_id` has
effective decision `include` or `uncertain` (ignore `error` tombstones). Count each article
once. Use it in every place that today selects `decision == "uncertain"` and `stage == "abstract"`
for full text:

- `services/screening.get_fulltext_eligible_articles` (keep the resume cursor behaviour)
- `GET .../fulltext-eligibility` in `api/screening.py` (~line 720); rename fields only if the
  frontend is updated in the same commit (`types.ts` must mirror `schemas.py`)
- the retrieval task in `tasks/fulltext.py` (what gets fetched)
- `services/exclusion.fulltext_reason_counts` → `reports_sought` / `reports_not_retrieved`
  (this also fixes finding 2: scoped to the active criteria and using the effective decision)

PRISMA (`api/export.py` `PRISMAFlowCountsOut`), methods text (`services/reporting.py`) and the
readiness checklist must agree with the new rule:
- `studies_included` = articles whose **full-text** effective decision is `include` under the
  active criteria. Abstract passes with no full-text decision yet are not included; readiness
  shows them as an open item ("N articles passed abstract screening but have no full-text
  decision").
- Update the comments in `schemas.py` (`studies_included`, `reports_sought`).
- Check: `reports_sought = fulltext_assessed + reports_not_retrieved + awaiting`, and say so in a
  test.

Frontend:
- `src/lib/workflow.ts` and `src/lib/nextAction.ts`: drive the Full text step and "Get full
  texts" from the eligibility endpoint's candidate count, not from `included_count`. `useWorkflow`
  must load it whenever abstract screening has results, not only when `included_count > 0`.
  Step detail: "`<assessed>` of `<candidates>` assessed".
- `FulltextPage.tsx` and `NeedsPdfTable.tsx` list candidates (include + uncertain), not only
  `decision: 'uncertain'`. If the results API has no way to ask for that, add a query option
  to the backend (e.g. `fulltext_candidate=true`) rather than fetching twice and merging.
- Copy: the results page's uncertain action toast "Marked as needs full text" stays; the
  overview/guide text must not say only uncertain articles get full text.

Tests: candidates include an overridden-to-include article and an include; exclude an
overridden-to-exclude uncertain one, a stale-criteria one and an error tombstone; PRISMA numbers
add up; `workflow.test.ts` cases for 0 include / 40 uncertain and 30 include / 0 uncertain.

## 2. (covered by 1) `reports_sought` scope and overrides

## 3. Calibration: a failed model call is not a decision
`api/calibration.py` ~line 207 stores `model_decision="uncertain"` when there is no result.
Store `"error"` instead (it is a `String` column, no migration), leave `error` items out of
`_pairs` / `_summary` / kappa and out of `_item_out`'s `agrees`, and show them in the round as
"Model could not assess this one" with a count in the summary. `services/calibration.py`
`INCLUDE_LIKE` must not contain `error`. Test: 10 items, 3 errors → kappa computed on 7.

## 4. Results list: no silent cap at 5,000
`src/hooks/useScreeningResults.ts` `useAllScreeningResults` stops at `MAX_PAGES = 25`. Page until
`items.length >= total`. Then, if the run has more than 5,000 results, show a warning `Banner` on
the results page ("Showing the first N of M; counts may be incomplete") rather than hiding it.
Prefer server-side counts for the tab badges if an endpoint already returns them. Test the hook's
paging logic with a mocked `api`.

## 5. Articles "Not screened" and decisions follow the active criteria
`api/search.py` ~line 549 (`not_screened`) and `_latest_decisions` (~line 561): scope to the
active `criteria_id` and treat `decision == "error"` as not screened, matching
`get_unscreened_articles()`. With no active criteria, everything is "not screened". Test: after
saving criteria v2, counts report all articles as not screened and no v1 badge is shown.

## 6. Exclude on an abstract result must not ask for a full-text reason
The override endpoint's 422 check (`api/screening.py`, the route calling `_apply_override`) looks
at the article's **newest** result, which is the full-text one once full text was screened. Make
the request identify the result being changed (`result_id` or `stage` in the body; mirror in
`types.ts` and `api.ts`), override exactly that row, and require a reason only when **that row**
is `stage == "fulltext"`. Keep old clients working: when neither is sent, use the abstract
result if one exists. `ScreeningResultsPage.tsx` sends the selected row's id. Test both stages.

## 7. Dates searched are calendar dates, not UTC instants
- `src/lib/upload.ts` `todayISO()`: build `YYYY-MM-DD` from local `getFullYear/getMonth/getDate`.
- `UploadHistory.tsx` (~line 49), `EditUploadDialog` and anywhere else showing `date_searched`:
  format the `YYYY-MM-DD` string without a time-zone conversion (split the parts, or pass
  `timeZone: 'UTC'` when formatting a date-only value). Add a small `formatDateOnly()` in
  `src/lib/` and use it for every date-only field. Vitest with `TZ=America/New_York` behaviour
  simulated (pass a fixed date into the function rather than relying on the machine's zone).

## 8. Screening "complete" always reaches the browser
`tasks/screening.py` ~line 342: on failure of `_record_finished`'s commit, `await db.rollback()`
in the `except`. Publish the WebSocket complete event **before** recording the activity event,
or record it in its own session. Make the `screening.completed` activity event idempotent: write
it only if none exists for that run (concurrent chunks call `_maybe_complete_run`). Tests: a
failing activity insert still publishes complete; two concurrent completions log one event.

## 9. `ReviewType` import rule
`api/calibration.py` line 10 imports `ReviewType` from `litprism.screen`. CLAUDE.md allows that
only in `api/screening.py`. Move the conversion into a small helper in `api/screening.py` (or the
screening service) and call it from calibration; import `ReviewType` from `enums.py` elsewhere.
`tests/` must still pass; no behaviour change.

## 10. PR #105 description
After merging into `feat/ui-redesign`, update PR #105's body (`gh pr edit 105 --body-file …`):
add this fix to the session list, add question 29's answer ("Reports sought now counts every
abstract pass; not retrievable is counted on its own"), and change test-script step 10 to say
full text covers includes **and** uncertain articles. Keep everything else.

---

## How to test on the preview (after the backend is deployed)
1. In a review with abstract screening done, open **4 Full text**: the count covers included
   **and** uncertain articles. The overview's next step is "Get full texts" when any exist.
2. On the abstract results, press **e** on an article that already has a full-text result: it is
   excluded without asking for a reason. At full text, excluding still asks for one.
3. PRISMA: Reports sought = assessed + not retrieved + awaiting; Studies included = full-text
   includes only.
4. Upload a file: "Date searched" defaults to today's local date and shows the same date in the
   upload list.
5. Save a new criteria version: **Articles → Not screened** shows every article.

## Done when
All ten items fixed, each with its test; `npm run build`, `npm run lint`, `npm test`, backend
`pytest`, and ruff on changed Python files pass; the brief's accessibility checklist and
walkthrough applied to touched screens.
