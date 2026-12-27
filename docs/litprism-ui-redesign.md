# LitPrism — UI redesign brief (Sessions 17.x and 18.x)
> Reference document for Claude Code. Do not modify.
> Shared by every Session 17.x / 18.x spec. Read this first, then only your session's doc.
> Mockup canvas (25 screens, journey map, edge cases): https://claude.ai/artifact/VnHBzaTExr3hAW6iTMSdmH

---

## Why

The frontend works but is hard to evolve and hard to follow:

- ~590 inline `style={{…}}` objects, 167 hard-coded hex colours and 195 hand-typed font sizes
  across `src/components` and `src/pages`; only 3 files use the installed shadcn/ui components.
- The shadcn colour variables (`--background`, `--primary`, `--border`, `--ring`…) are never
  defined in `src/index.css`, so the shadcn components that *are* used render without a theme.
  `src/App.css` is leftover Vite boilerplate and is not imported.
- Text is 12–13 px almost everywhere and never heavier than 500, so there is no hierarchy.
- The sidebar mixes workflow steps with tools; its items are `<div onClick>` (not keyboard
  reachable); hover is done in JS; delete uses `window.confirm`; icons are `☰ ‹ ›` characters.
- The order of work does not match how systematic reviews are run.

## Decisions (made by the developer, 2026-12-26 — do not re-litigate)

1. **Workflow order:** Question & criteria → Find articles → Screen abstracts → Full text → Report.
   Criteria come **before** search (Cochrane/PRISMA: fix eligibility before searching).
2. **All new features are in scope:** calibrate step, spot-check of model excludes, one required
   reason per full-text exclusion, upload source details for PRISMA-S, activity/audit log,
   PRISMA counts split by automation vs human, auto-drafted "how AI was used" methods text.
3. **Visual direction:** calm research tool. Inter; warm stone neutrals; one indigo accent.
4. **Styling:** Tailwind v4 utilities + shadcn/ui on top of the design tokens below. No new inline
   `style={{…}}` objects except for truly dynamic values (a progress bar's width).

## Research behind it (keep the product honest to this)

| Practice (Cochrane Handbook, PRISMA 2020, PRISMA-S, RAISE) | What LitPrism does |
|---|---|
| Question and criteria fixed before searching | Wizard captures PICO and drafts criteria; criteria step comes first |
| Every database search recorded: string, date, filters, count | Search runs locked and logged; uploads ask for database, date and string |
| Duplicates removed before screening, count reported | Dedup log; "Duplicates merged" tab |
| Pilot screening to calibrate reviewers and criteria | **Calibrate**: 10 random articles, user's call first, agreement + kappa |
| Two independent reviewers; unsure = keep | Model = reviewer 1 with a quote per criterion; user = reviewer 2 for uncertain + a **random spot-check** of excludes |
| Full-text exclusions each have one reason; not-retrieved counted | Required **exclusion reason** at full text; "Not retrievable" action |
| Report automation vs human exclusions; model, version, prompt | PRISMA split counts; model + prompt version on every result; **methods text**; **activity log** |

## Design principles

1. **A person decides.** The model suggests; nothing is excluded without a human able to see and
   overturn it. "Uncertain" always means *kept*.
2. **Evidence next to every call.** Each decision shows the quote it rests on, per criterion.
3. **Audit trail by default.** Criteria versions, model + prompt, overrides and who made them are
   recorded and exported without the user asking.
4. **One obvious next step.** The sidebar shows where the review stands; the overview names the
   single most useful action.
5. **Every state is designed.** Empty states say why and offer the next action; loading shows the
   page's shape (skeletons); errors say what happened, whether anything was lost, and what to do.

## Design tokens

Define these in `src/index.css` (Session 17.1) as Tailwind v4 `@theme` tokens **and** map them to
the shadcn variable names so `src/components/ui/*` pick them up. Dark mode: provide `.dark`
values (stone-900 surfaces, indigo-400 primary); a toggle is optional, tokens are required.

| Role | Light value | Notes |
|---|---|---|
| ink (text primary) | `#1c1917` | stone-900 |
| text secondary | `#57534e` | stone-600, 7:1 on white |
| text tertiary | `#78716c` | stone-500, 4.8:1 on white — the lightest allowed for text |
| border | `#e7e5e4` | stone-200 |
| border strong / inputs | `#d6d3d1` | stone-300 |
| surface | `#ffffff` | cards, sidebar, header |
| background | `#fafaf9` | page |
| muted | `#f5f5f4` | chips, tracks |
| primary (the indigo) | `#4338ca` | indigo-700; hover `#3730a3` (`accent-hover`). Classes: `bg-primary`, `text-primary`, `ring-ring` |
| accent soft | `#eef2ff` / `#e0e7ff` | selected nav item, include badge bg. Classes: `bg-accent-soft`, `bg-accent-soft-2` |
| include | bg `#e0e7ff`, fg `#3730a3` | |
| exclude | bg `#f5f5f4`, fg `#44403c` | |
| uncertain / warning | bg `#fef3c7`, fg `#92400e`, bar `#f59e0b` | |
| error / destructive | bg `#fee2e2`, fg `#991b1b`, border `#fecaca` | |
| radius | 8 px controls, 10 px banners, 12 px cards | |

**Naming (as built in 17.1):** "the indigo" is `primary`. In shadcn, `accent` means the *pale*
indigo hover and selected background (`bg-accent` = `#eef2ff`), not the indigo. Use `bg-primary`
for indigo buttons and fills, and never `bg-accent`.

Decision colours differ in lightness, not only hue (colour-blind safe). Never use red/green as
the only signal.

**Type scale (Inter, `font-variant-numeric: tabular-nums` on numbers):**
page title 26–28/1.25 bold · section 16–20 semibold · body 14/1.6 · meta 12–13 · eyebrow 12
semibold uppercase tracking 0.04em · big stat 26–28 bold. Minimum text size 12 px.

**Touch targets:** primary actions ≥ 44 px tall, others ≥ 32 px. Icon-only buttons have
`aria-label`. All navigation is `<a>`/`<Link>`; all actions are `<button>`.

## App shell (Session 17.2)

- **TopNav** (56 px): logo → dashboard; breadcrumb with project name; credits chip (members, only
  when `/me` returns credits — Session 16.3); "Guest session · Sign in to save" for guests;
  Guide toggle; account menu.
- **ProjectSidebar** (248 px, collapsible): Overview, then **Workflow** with five numbered steps,
  each showing a status dot (done ✓ / current ring / todo grey), one-line status text and, while a
  run is active, a thin progress bar. Then **Tools**: All articles (count), Uploads, Check my
  labels, Activity log. Screening runs are no longer listed as sub-items.
- **Phone (<768 px):** header with menu + Guide icons; bottom tab bar: Overview, Screen,
  Articles, Report; sticky bottom decision bar on review screens.

## Screen map (route → mockup board)

| Route | Board | Session |
|---|---|---|
| `/login` (AuthGate) | Sign in / guest | 17.3 |
| `/` | Dashboard | 17.3 |
| `/projects/new` | New review wizard (Review → Question/PICO → Draft criteria) | 17.3 |
| `/projects/:id` | Project overview | 17.3 |
| `/projects/:id/criteria` | Criteria editor | 17.5 |
| `/projects/:id/criteria/history` (new) | Criteria versions + stale results | 17.5 |
| `/projects/:id/search` | Search builder; Search running → done | 17.4 |
| `/projects/:id/upload` | Upload with dry-run check | 17.4 (+18.3 fields) |
| `/projects/:id/articles` | Articles + duplicates | 17.4 |
| `/projects/:id/calibrate` (new) | Calibrate on a sample | 18.4 |
| `/projects/:id/screening` | Start a screening run; Run in progress | 17.5 |
| `/projects/:id/screening/results` | Review results (tabs incl. Spot-check, Errors) | 17.5 (+18.5) |
| `/projects/:id/fulltext` (new) | Retrieve full texts; Full-text decisions + reasons | 17.5 (+18.2) |
| `/projects/:id/prisma` | PRISMA 2020 flow + pre-publish checklist | 17.5 (+18.6) |
| `/projects/:id/export` | Export + AI-use statement | 17.5 (+18.6) |
| `/projects/:id/label-check` | Check against my labels | 17.5 |
| `/projects/:id/activity` (new) | Activity log | 18.1 |
| — | Empty + loading states; Errors, limits + guests | every session |

Where a mockup shows a feature whose backend arrives in an 18.x session, the 17.x session builds
the layout without that control (or hides it) rather than faking data.

## Copy rules

Plain words, sentence case, no jargon without a gloss. Say what happened, whether anything was
lost, and the next action ("Paused: you've used this month's 500 credits. 684 of 1,102 done and
kept. Resumes on 1 January."). Uncertain is never "rejected". Numbers use `toLocaleString()`.

## Definition of done for every 17.x / 18.x session

- `npm run build` and `npm run lint` pass in `apps/litprism-app/frontend`.
- Backend (if touched): `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest tests/ -q`.
- No new inline style objects for static styling; no raw `fetch` outside `src/lib/api.ts`.
- Every screen touched has its empty, loading and error state (see the States boards).
- Keyboard: every control reachable with Tab, visible focus ring (`--ring`), Escape closes dialogs.
- Works at 390 px wide.
- The PR body lists **"How to test on the preview"**: the clicks an end user makes to see each change.
