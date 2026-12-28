# LitPrism — Feature: one-click sample review

> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/backend/` and `apps/litprism-app/frontend/`
> Prereq: Sessions 17.2–18.6 and `fix/ui-redesign-review` built on `feat/ui-redesign`. Read
> `docs/litprism-ui-redesign.md` (tokens, components, accessibility checklist, first-time-user
> walkthrough).
> Branch: `feat/sample-review` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Why

The "New to systematic reviews? Try a sample review" box on Your reviews (`SampleData.tsx`) asks
people to download four files (.ris, .json, two .csv), upload one, copy another into the criteria
form and upload a third on "Check my labels". A new user gets lost after the first download.
**Decision from the developer (2026-12-28): everything happens in the UI with a few clicks;
nobody downloads or uploads a file to try the sample.**

The backend already has everything: `services/benchmark_data/wilson-disease.json` holds the 150
records (title, abstract, doi, year), the authors' labels (29 relevant), the criteria and the
source and licence note. Build on it; do not add another copy of the data.

## User flow (what done looks like)

1. Your reviews shows a **Sample review** card: one sentence on what it is (150 real records from
   a published review on Wilson disease therapies, with the authors' decisions), and one primary
   button **Open the sample review**. No download links.
2. One click creates a review named **"Sample: Wilson disease therapies"** that already has the 150
   records and the review's criteria, and opens its Overview. It never starts screening by itself
   (screening calls the LLM).
3. The Overview of a sample review shows a **sample guide** above the usual content, three steps
   with one action each, ticked off as they are done:
   1. **Read the criteria** → link to the Criteria page (prefilled; the user may edit them).
   2. **Screen the 150 abstracts** → the existing "Start screening" action (same confirmation and
      cost note as a normal review).
   3. **Compare with the authors' decisions** → opens "Check my labels", where a sample review shows
      one button **Compare with the authors' decisions** instead of the CSV upload. Enabled once
      screening has results.
4. If the user already has a sample review, the card button reads **Continue the sample review**
   and opens it; a small secondary action **Start over** creates a fresh one (the old one stays
   until the user deletes it, like any review).

Guests (read-only members) see the card but the button is disabled with the usual "ask the
owner" explanation, matching how other costly actions behave for guests.

---

## Backend

### 1. `projects.sample_slug`

New nullable column `projects.sample_slug: str | None` (Alembic migration, additive only; make
sure its `revision` id is new and its `down_revision` is the current single head:
`tests/test_migrations.py` checks both). Add `sample_slug: str | None` to `ProjectOut` and to
`types.ts`.

### 2. `POST /projects/sample`

Body `SampleProjectCreate { slug: str = "wilson-disease", fresh: bool = false }`. Same auth as
`POST /projects` (any signed-in user, project owned by them).

- Unknown slug → 404.
- `fresh=false` and the user already owns a project with that `sample_slug` → return it, 200.
- Otherwise create, in one transaction, and return 201:
  - the `Project`: name `"Sample: " + dataset.name`, `research_question` = `dataset.description`,
    `review_type` systematic, `owner_id` = user, `sample_slug` = slug;
  - criteria **version 1** from `dataset.criteria` (reuse the criteria service code path used by
    `POST /criteria`, so versioning stays in one place);
  - one `UploadRecord` with `source_label` "Sample dataset", `platform` "LitPrism sample",
    no date searched, and the 150 `Article` rows linked to it (title, abstract, doi, year). Reuse
    the article-insert code from `api/upload.py` by moving it into a service function both call;
    do not copy it. No deduplication needed beyond what that function already does;
  - activity events as for a normal create and upload ("Created the review …", "Added 150 records
    from the sample dataset").
- Never stores the labels on articles or results: they stay in the dataset file.

### 3. `POST /projects/{project_id}/screening/label-check/sample`

Same response as the CSV label check (`LabelCheckOut`), with the labels taken from the project's
dataset. 404 if `sample_slug` is null. Depends on `get_owned_project` like the CSV route. Move the
comparison into one service function used by both routes, so the two can never disagree.

### Tests (pytest, in-memory SQLite, no LLM)

- creating a sample: 201, 150 articles, one upload record, criteria v1 equal to the dataset's,
  `sample_slug` set, activity events written;
- second call returns the same project (200); `fresh=true` makes a new one;
- another user gets their own sample, never someone else's;
- unknown slug 404;
- label check on a sample with fake screening results gives the expected counts; on a normal
  project 404;
- `tests/test_auth.py` keeps passing (both routes are covered by its route walk).

## Frontend

- `src/lib/api.ts` + `src/hooks/useProjects.ts` (or the existing projects hook file):
  `createSampleProject({ fresh })` mutation; label-check hook gets `compareSampleLabels()`.
- Replace `SampleData.tsx` with `SampleReviewCard.tsx` on the Dashboard: the copy and button from
  the flow above; "Continue"/"Start over" when a project with `sample_slug` exists in the list.
  On success navigate to the project's Overview.
- **Remove the download list everywhere** (Dashboard, `UploadPage`, `LabelCheckPage`). Keep the
  files in `public/samples/` and add one quiet text link "Download the sample files" in the
  source note on the Benchmarks page, for people who want them for another tool.
- `SampleGuide.tsx` on the Overview of a sample review (only when `sample_slug` is set): the three
  steps, each with its state (to do / done) from data the Overview already loads (criteria exist,
  screening results count, label check done in this session). Dismissible per project
  (localStorage), with a way to bring it back from the Overview.
- `LabelCheckPage`: for a sample review, a primary button **Compare with the authors' decisions**
  replaces the CSV picker (the CSV picker stays available behind "Use my own CSV instead").
  The results view is the existing one.
- Copy: plain words, no jargon beyond what the screen already uses; follow the redesign's tokens
  and components; meets the accessibility checklist (focus order, 44 px targets, live region for
  the comparison result).

### Frontend tests

Vitest for the card's state logic (no sample / existing sample) and the guide's step states.
`npm run build`, `npm run lint`, `npm test` pass.

## Out of scope

- Other sample datasets (the slug parameter allows them later).
- Starting screening automatically.
- Changing the Benchmarks feature.

## How to test on the preview

1. Your reviews → **Open the sample review**. A review "Sample: Wilson disease therapies" opens
   with 150 articles and criteria already filled in, and the sample guide on top.
2. Follow the guide: open the criteria, start screening, wait for it to finish.
3. **Compare with the authors' decisions** shows agreement with the 29 included records, without
   uploading anything.
4. Back on Your reviews the card says **Continue the sample review**; **Start over** makes a new
   one.
5. No screen in the app shows the four download links any more, except the one link on Benchmarks.
