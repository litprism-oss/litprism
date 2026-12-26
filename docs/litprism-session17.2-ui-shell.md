# LitPrism — Session 17.2: App shell + new workflow order
> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/frontend/` only
> Prereq: Session 17.1 merged. Read `docs/litprism-ui-redesign.md` first.
> Branch: `feat/ui-shell`
> Next: Session 17.3 (start pages)

---

## What this session does

Rebuilds the frame around every page and switches the product to the research-backed order:
**Question & criteria → Find articles → Screen abstracts → Full text → Report.**
Mockup boards: any project screen (sidebar + header), "Phone: overview", "Phone: review".

### 1. `src/lib/workflow.ts` (new)

Pure functions, unit-testable, used by the sidebar, overview and phone tab bar:

```ts
export type StepKey = 'protocol' | 'find' | 'screen' | 'fulltext' | 'report'
export type StepStatus = 'done' | 'current' | 'todo'
export interface StepState { key: StepKey; label: string; to: string; status: StepStatus; detail: string; progress?: number }
export function workflowSteps(input: WorkflowInput): StepState[]
```

`WorkflowInput` is built from data the hooks already return: project (`article_count`,
`screened_count`, `included_count`, `has_criteria`), active criteria (version, number of rules),
search runs, screening runs (active run progress), full-text status (`GET /fulltext/status`).
Status rules:
- protocol: done when active criteria exist; detail "Criteria v2 · 8 rules", else "Draft from your question".
- find: done when `article_count > 0` and no search is running; running search → current with progress.
- screen: current when articles + criteria exist and not every article has an abstract decision; progress from the active run.
- fulltext: current once any article is included at abstract stage; detail "48 of 129 assessed".
- report: current when abstract screening is complete; done never (it's always available).
The first non-done step is `current`; later ones `todo`. Steps are never disabled — every page
must handle "not ready yet" with an EmptyState (see States board).

### 2. `src/lib/nextAction.ts`

New order: no criteria → "Write your criteria" (`/criteria`); no articles → "Find articles"
(`/search`); searching → "View search progress"; not screened → "Start screening"; uncertain > 0 →
"Review N uncertain"; included at abstract stage but full text not assessed → "Get full texts";
else "View PRISMA flow". Update `ProjectOverviewPage` call site minimally (full redesign is 17.3).

### 3. `src/components/layout/ProjectSidebar.tsx` (rewrite)

- Real `<Link>`s, `aria-current="page"`, no JS hover handlers, Tailwind only.
- Overview → "Workflow" eyebrow → five steps from `workflowSteps()` → divider → "Tools":
  All articles (count), Uploads, Check my labels, Activity log (link hidden until 18.1 ships:
  render only if the route exists — keep a `TOOLS` array with a `ready` flag).
- Remove the per-source / per-upload / per-run sub-items. Run deletion moves to the screening
  page (17.5); keep `ConfirmDialog` there.
- 248 px; collapse to a 56 px icon rail (not 0 px) with tooltips; state in `useUIStore`.

### 4. `src/components/layout/TopNav.tsx` (rewrite)

Logo (lucide `Triangle`-style mark + "LitPrism") → dashboard; breadcrumb with project name
(truncate); right side: credits chip **only if** `/me` returns a credits field (add optional
`credits_remaining?: number` to `MeOut` in `types.ts` only if the backend has it — otherwise
omit the chip entirely, Session 16.3 adds it); guest → "Guest session" + "Sign in to save";
Guide toggle (`HelpCircle`); account dropdown (`ui/dropdown-menu`).

### 5. `src/components/layout/AppLayout.tsx`, `MobileTabBar.tsx`

- Tailwind layout; main content max-width 1120–1200 px, padding 28/36 px.
- Phone: header with menu (`Menu` icon, opens sidebar in `ui/sheet`) + Guide; bottom tab bar
  Overview · Screen · Articles · Report (lucide icons, 64 px, labels).
- `GuidancePanel`: restyle to tokens only; update `guideContent.ts` step order/text to the new order.

### 6. Routes

Add `projects/:projectId/fulltext` → temporary page that renders the existing full-text
retrieval UI (moved, not redesigned, from wherever it lives now) so the Full text step has a
destination. Add `projects/:projectId/criteria/history` → existing `CriteriaVersionHistory`
in a page wrapper. Redesign of both is 17.5.

## Tests

No frontend test runner exists yet. Put `workflowSteps` / `nextAction` cases in a plain
`src/lib/workflow.test.ts` **only if** you add Vitest (`npm i -D vitest`, `"test": "vitest run"`,
and a CI step). Do add it: 8–10 cases covering each status rule.

## Checks

`npm run build`, `npm run lint`, `npm test`; Tab through the sidebar; 390 px width.

## How to test on the preview

1. Open a project: sidebar shows five numbered steps with ✓ / ring / grey and one-line status.
2. New empty project: "Question & criteria" is current; the overview button says "Write your criteria".
3. Collapse the sidebar: icon rail with tooltips. Phone width: bottom tab bar + menu sheet.
4. Guest: header shows "Guest session · Sign in to save".
