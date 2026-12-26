# LitPrism — Session 17.4: Find pages (search, progress, upload, articles)
> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/frontend/` only
> Prereq: Session 17.3 merged. Read `docs/litprism-ui-redesign.md` first.
> Branch: `feat/ui-find`
> Next: Session 17.5 (screen + report pages)

---

## Screens (mockup page "4 · Find articles")

### `SearchPage.tsx` + `components/search/*` — board "Search builder"
- `PageHeader` "Find articles" + one-line explanation of blocks (OR inside, AND between).
- Tabs: **Build from PICO** · **Write my own query** · **Upload results instead** (links to Uploads).
- PICO mode: one card per concept block (Population, Intervention, Study design…) with removable
  term chips and "+ synonym"; an "AND" divider between blocks. Blocks prefill from the project's
  PICO / criteria. Keep `canonicalQuery` and the existing query-mode semantics (fix/search-page-ux).
- "Query as it will run" card with per-source tabs (PubMed / Europe PMC / Semantic Scholar) showing
  the translated string in monospace (existing `QueryPreview`), Copy and Edit as text.
- Right column (stacks on phones): **Sources** with checkbox + live estimated count per source
  (existing scope preview), "Expected after duplicates"; **Filters** (years, language, preprints);
  **Run** card explaining that running locks the search for PRISMA-S, primary
  "Run search · ≈ N records", secondary "Save as draft".
- Keep existing 429 handling and button states; render them with `Banner`.

### `SearchProgress.tsx` — board "Search running → done"
- While running: row per source with status badge (Done / Fetching / Queued / Retrying), count,
  bar, and a plain-language note (e.g. rate-limited → "Trying again in 20 s, nothing is lost").
  "You can leave this page" note. Cancel as ghost button.
- When finished: "1,470 records found, 1,284 kept" + "Locked for reporting" badge; table of source,
  records, date searched, plus a duplicates-removed row; missing-abstract enrichment note;
  actions "See articles" and primary "Screen abstracts" (Calibrate arrives in 18.4 — point at the
  screening page until then).
- Failure per source: error `Banner` with Retry / Continue without it (see Errors board).
- Zero results: `EmptyState` "0 records found" with a concrete suggestion.

### `UploadPage.tsx` + `components/upload/*` — board "Upload with dry-run check"
- Dropzone card listing accepted formats and sources (RIS, NBIB/MEDLINE .txt, BibTeX, CSV, Excel).
- After choosing a file, call the existing **dry-run** endpoint and show a "Checked, not imported
  yet" card: field coverage bars (title, abstract, DOI, year), warnings (missing abstracts → will
  enrich; likely duplicates → will be linked), primary "Import N records", ghost "Cancel".
- Leave room in the card for "Where did this come from?" fields — **add them in 18.3**, not now.
- Earlier uploads table: file, source, records, added.
- Errors: unreadable CSV → column-mapping message; guest > 5 MB → locked `Banner` (Errors board).

### `ArticleListPage.tsx` + `ArticleRow`, `ArticleQualityBanner` — board "Articles + duplicates"
- `PageHeader` "All articles" + Export list.
- Enrichment `Banner` (info) with progress bar while abstracts are being fetched.
- Tabs with counts: Kept · Duplicates merged · No abstract · Not screened (use existing query
  params; add the cheapest missing filter to the backend only if a tab can't be served — include a test).
- Search box, Source filter, Year filter; a real `<table>` (header row, one row per article):
  title + authors/journal/year, "Found in" source chips, abstract status badge, decision badge.
- Pagination with disabled Previous on page 1. Loading: `SkeletonTable`.

## Remove
Inline styles in every file touched; old `lp-*` phone helper classes once nothing uses them.

## How to test on the preview
1. New review → Find articles: PICO blocks are prefilled; per-source counts update as you edit chips.
2. Run search: per-source progress; finished summary says how many duplicates were removed.
3. Upload a RIS file: see the check card before anything is imported; import; it appears in the table.
4. All articles: tabs with counts, search and filters, duplicates tab lists merged records.
