# LitPrism — Session 17.5: Screen + report pages, all states, legacy cleanup
> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/frontend/` only
> Prereq: Session 17.4 merged. Read `docs/litprism-ui-redesign.md` first.
> Branch: `feat/ui-screen-report`
> Next: Session 18.1 (audit trail)

This is the largest UI session. If it grows past ~2,500 changed lines, split the PR into
**17.5a** (criteria + screening + results) and **17.5b** (full text + PRISMA + export + labels +
cleanup) on branches `feat/ui-screen` and `feat/ui-report`, each with its own PR.

---

## Screens

### Criteria — boards "Criteria editor", "Criteria versions + stale results"
- `CriteriaPage`: `PageHeader` with "Version N · active" badge, Version history, primary
  "Save as version N+1". Info `Banner` when saving will make results stale (use `stale-count`).
- Two columns: "Include if all are true" (I1…) and "Exclude if any is true" (E1…): each criterion
  a row with its id chip, editable text and remove button; "Add … criterion". A "from PICO" tag on
  drafted ones is optional.
- "When should the model say uncertain?" card: slider for `uncertain_threshold` with "More automatic
  ↔ Safer" labels and the recommended value per review type.
- Validation: too-vague criterion hint is optional; empty criterion blocks save.
- `criteria/history` page: version list (left) + diff of changes vs previous version (right):
  struck-through old text, new text, "added"/"changed" badges, "Unchanged: …". Stale-results
  warning `Banner` with "See the N" and "Re-screen N" (+ credit estimate if available).

### Screening — boards "Start a screening run", "Run in progress"
- `ScreeningPage` setup: "Which articles?" radio cards (Not screened yet / Out of date with
  criteria vN / Everything — counts, disabled when 0), stage, criteria version. Spot-check select
  appears in 18.5 (omit now). Side card: cost (only if credits exist, 16.3) or article count, time
  estimate, what is recorded, primary "Start screening N".
- Run in progress: big progress bar, counts by decision, errors, ETA; Pause / Cancel run (with
  `ConfirmDialog`); "Latest decisions" live list from the existing WebSocket/Redis progress;
  "If something goes wrong" card (paused, errors retried, connection lost). Paused / cancelled /
  failed / completed states each have their own header text and primary action (Resume, Retry
  failed, Review results).
- Run list with delete (moved here from the sidebar, uses `ConfirmDialog`).

### Results — board "Review results"
- `PageHeader`: "684 of 1,102 screened · criteria v2" + "The model is reviewer 1; you are reviewer 2".
- Tabs with counts: **To review** (uncertain) · Include · Exclude · Overridden · Errors (Spot-check
  tab arrives in 18.5). Errors tab keeps retry-failed.
- Left: search, sort (lowest confidence first), table (article, decision badge, confidence,
  criteria summary "4 met · 1 unclear"); selected row highlighted.
- Right detail panel: ids + link, reason `Banner`, criteria with ✓ / ? markers and quoted evidence,
  three ≥44 px buttons Include / Exclude / Full text, optional note (saved with the override).
- **Keyboard:** J/K next/previous, I/E/F decide, `/` focuses search; shown as a hint line. Scope the
  listener to the results page and ignore it while typing in inputs.
- Phone: list → full-screen detail with sticky decision bar (board "Phone: review").

### Full text — boards "Retrieve full texts", "Full-text decisions + reasons"
- `/fulltext`: stats (Sought, Retrieved, Need you, Not retrievable), info `Banner` for PDFs the user
  must supply, tabs, table with status badge (PMC open access / Unpaywall / Paywalled / Scanned PDF /
  Not retrievable) and per-row actions (Upload PDF, Not retrievable — the latter needs 18.2's
  field; hide until then).
- Full-text screening view: reader card with the model's suggestion banner and highlighted
  passage, Include / Exclude; the required reason select is 18.2 (omit now). Side: progress.

### Report — boards "PRISMA 2020 flow", "Export + AI-use statement", "Check against my labels"
- `PRISMAPage`: PRISMA 2020 layout with Identification / Screening / Included sections, main boxes
  left, exclusion boxes right, arrows; per-source counts. Automation-vs-human split and reasons
  arrive in 18.2/18.6 — show what `prisma-counts` returns today. Pre-publish checklist card
  (uncertain all decided, full texts retrieved or marked, no stale results) from existing data.
- `ExportPage`: References card (format rows with badge, description, Download; "Which articles"
  select) and Reporting card (PRISMA-S .docx, PRISMA flow). The methods-text card is 18.6.
- `LabelCheckPage`: four stat tiles (sensitivity, specificity, kappa, work saved), confusion matrix
  table, "studies the model missed" table — use what `LabelCheckOut` already returns.

## States (boards "Empty + loading states", "Errors, limits + guests")
Implement every case on both boards that applies to pages touched in 17.x, using `EmptyState`,
`Skeleton*` and `Banner`. Cases that depend on 16.3 (credits) or 18.x are out of scope.

## Legacy cleanup (last commit of the session)
- Remove the legacy CSS variables from `index.css` and the `lp-*` helpers.
- `grep -rn "style={{" src --include=*.tsx | grep -v components/ui` → only dynamic values remain
  (progress widths, etc.). List any leftovers in the PR body.

## How to test on the preview
1. Criteria: add/remove criteria, move the slider, save → v2; history shows the diff and stale banner.
2. Screening: choose which articles, start, watch live progress, pause and resume.
3. Results: J/K and I/E/F work; overriding updates the tab counts; phone view has the bottom bar.
4. Full text, PRISMA, Export, Check labels match their boards.
5. Try the empty project and an expired session: every page shows a designed state.
