# LitPrism — Session 17.3: Start pages (sign in, dashboard, wizard, overview)
> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/frontend/` (+ one small backend helper, below)
> Prereq: Session 17.2 merged. Read `docs/litprism-ui-redesign.md` first.
> Branch: `feat/ui-start`
> Next: Session 17.4 (find pages)

---

## Screens (mockup page "2 · Start a review")

### `LoginPage.tsx` — board "Sign in / guest"
Two columns (stack on phones): headline + three ✓ promises; card with Google, GitHub, divider,
"Try it as a guest" and the guest limits line ("5 MB uploads, 5 preview articles a day, kept 30
days, moves to your account when you sign in"). Keep all existing Supabase logic.

### `DashboardPage.tsx` + `ProjectGrid`, `ProjectCard` — board "Dashboard"
- `PageHeader` "Your reviews" + "New review" primary.
- Search box (client-side filter by name) and sort (last edited / name / created).
- Card: review-type badge, "Edited 2 h ago", name (16 semibold), "Step 3 of 5 · Screen abstracts"
  + percent + thin bar (from `workflowSteps`), optional attention badge ("37 uncertain to review",
  "Ready to export"). Whole card is one `<Link>`.
- "New to systematic reviews? Open sample review" card if `SampleData` exists; else omit.
- Empty: `EmptyState` "Start your first review" (States board).
- `ProjectOut` may not carry enough for the step/percent; if not, add the cheapest fields to the
  backend `ProjectOut` (e.g. `uncertain_count`, `fulltext_included_count`) with a test — that is the
  one allowed backend change in this session. Update `types.ts` to match.

### `NewProjectPage.tsx` + `NewProjectForm.tsx` — board "New review wizard"
Three steps with a stepper: **1 Review** (name, review type as three choice cards with one-line
explanations), **2 Question (PICO)** (research question, Population, Intervention, Comparison,
Outcome, optional Study designs), **3 Draft criteria** (editable list built from the PICO:
one inclusion criterion per filled PICO field + study design; one default exclusion "Conference
abstract, editorial, letter or protocol only"). "Create review" saves the project, then POSTs
criteria v1, then lands on the overview. "Skip for now" on step 3 creates the project without
criteria. Side card "Why this first" (copy on the board).
Drafting is deterministic string templates in `src/lib/draftCriteria.ts` — **no LLM call**.

### `ProjectOverviewPage.tsx` — board "Project overview"
- `PageHeader`: review-type badge, name, research question, "Edit project".
- **Next step card** driven by `nextAction()` — eyebrow, title, one-sentence why, secondary +
  primary actions (≥44 px).
- Four `StatCard`s in PRISMA order: Identified, After duplicates, Screened, Included so far.
- Active run card: stacked `ProgressBar` (include / exclude / uncertain / remaining) + legend +
  errors + ETA, only while a run exists.
- "Recent activity" card appears in 18.1 — leave a slot, render nothing yet.
- Loading: skeleton layout (States board "Loading: overview").

## Checks
Build, lint, tests (`draftCriteria` unit tests: each PICO field → criterion text; empty fields skipped).

## How to test on the preview
1. Sign-out → login page: two columns, guest option explains limits.
2. Dashboard: cards show step and percent; search filters; empty account shows the empty state.
3. New review: three steps; criteria drafted from PICO are editable; finishing lands on the
   overview with "Question & criteria" ✓ and "Find articles" current.
4. Overview of a project mid-screening: next-step card, four stats, live run bar.
