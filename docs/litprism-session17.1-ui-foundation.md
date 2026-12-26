# LitPrism — Session 17.1: UI foundation (tokens, type, shared components)
> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/frontend/` only — no backend changes
> Prereq: Sessions 7.1–16.2 merged ✅. Read `docs/litprism-ui-redesign.md` first.
> Branch: `feat/ui-foundation`
> Next: Session 17.2 (app shell + workflow order)

---

## What this session does

Lays the styling foundation every later session builds on. **Pages should look almost the same
afterwards** (slightly crisper type and colour); the visible redesign starts in 17.2.

1. **Design tokens** in `src/index.css`, from the brief's token table:
   - Tailwind v4 `@theme` block: `--color-ink`, `--color-text-2`, `--color-text-3`,
     `--color-line`, `--color-line-strong`, `--color-surface`, `--color-page`, `--color-muted`,
     `--color-accent`, `--color-accent-hover`, `--color-accent-soft`, `--color-accent-soft-2`,
     decision colours (`--color-include-bg/fg`, `--color-exclude-bg/fg`, `--color-uncertain-bg/fg/bar`,
     `--color-error-bg/fg/line`), radii, `--font-sans: Inter, system-ui, sans-serif`.
   - shadcn variables (`--background`, `--foreground`, `--card`, `--popover`, `--primary`,
     `--primary-foreground`, `--secondary`, `--muted`, `--muted-foreground`, `--accent`,
     `--destructive`, `--border`, `--input`, `--ring`, `--radius`) mapped to the same values,
     plus `@theme inline` so `bg-primary`, `border-border`, `ring-ring` etc. work.
   - `.dark` overrides for all of the above.
   - **Keep the old `--color-background-*`, `--color-text-*`, `--color-border-*`,
     `--border-radius-*` variables** but point them at the new tokens, so the ~590 existing inline
     styles pick up the new palette without being touched. Mark them `/* legacy: remove in 17.5 */`.
2. **Inter** via `@fontsource-variable/inter` (npm) imported in `src/main.tsx` — no Google Fonts
   network call. Base body text 14 px / 1.6.
3. **Delete `src/App.css`** (unused Vite boilerplate; confirm with `grep -rn "App.css" src`).
4. **Shared components** in `src/components/common/` (Tailwind classes only, no inline styles):

| Component | Props | Notes |
|---|---|---|
| `PageHeader` | `title`, `description?`, `back?: {label, to}`, `badge?`, `actions?` | h1 26 px bold; wraps actions under title on phones |
| `Banner` | `tone: 'info'\|'warning'\|'error'\|'locked'`, `title`, `children`, `action?` | `role="status"` (`alert` for error); lucide icon per tone |
| `EmptyState` | `icon`, `title`, `description`, `actions?` | dashed border card, as on the States board |
| `Skeleton` + `SkeletonText`, `SkeletonTable(rows)` | | `animate-pulse`, respects `prefers-reduced-motion` |
| `ConfirmDialog` | `open`, `title`, `description`, `confirmLabel`, `tone?: 'danger'`, `onConfirm`, `pending?`, `blockedReason?` | built on `ui/dialog`; replaces every `window.confirm` |
| `DecisionBadge` (restyle existing) | `decision`, `confidence?` | uses decision tokens |
| `StatCard` (restyle existing) | `label`, `value?`, `hint?`, `tone?` | skeleton when `value` undefined |
| `ProgressBar` | `value` 0–100, `segments?` | stacked segments for include/exclude/uncertain |

5. Replace the one `window.confirm` (sidebar "remove run") with `ConfirmDialog`. If the delete
   returns 409, show the server's message in the dialog (`blockedReason`) instead of a toast.
6. Add `npx shadcn@latest add tooltip dropdown-menu radio-group checkbox scroll-area` (CLI only —
   CLAUDE.md: never hand-write `src/components/ui/*`).

## What does NOT change

- No page layouts, routes, sidebar or nav (17.2+).
- No backend, no `api.ts`, no `types.ts` changes.

## Checks

- `npm run build`, `npm run lint` pass.
- `grep -rn "window.confirm" src` → nothing.
- Visual smoke: dashboard, a project overview and results still render; shadcn `Switch` and
  toasts now have colours.
- A small demo is **not** required; do not add a storybook.

## How to test on the preview (put in the PR body)

1. Open the preview, sign in or continue as guest.
2. Pages look the same but text is Inter and the accent is indigo.
3. In a project with a screening run, hover a run in the sidebar → × → a styled dialog (not the
   browser's grey box) asks to confirm.
