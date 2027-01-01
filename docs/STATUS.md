# LitPrism — build status and session specs

Where each build session stands, and the spec that describes it. Update the row when a
session's PR opens (`🔍 PR open`) and when it merges (`✅ Merged`). Specs for sessions before
17.x are local-only (gitignored); 17.x/18.x specs are in this folder and pair with
`docs/litprism-ui-redesign.md`.

The canonical product spec is `docs/litprism-spec-v7.md` (local only).

## Build status

### Packages

| Package | Status |
|---------|--------|
| `litprism-pubmed` | ✅ Complete — all tests passing |
| `litprism-europepmc` | ✅ Complete — all tests passing |
| `litprism-semanticscholar` | ✅ Complete — all tests passing |
| `litprism-crossref` | ✅ Complete — all tests passing |
| `litprism-screen` | ✅ Complete — all tests passing |

### App backend (`apps/litprism-app/backend/`)

| Session | PR | What landed | Status |
|---------|-----|-------------|--------|
| 7.1 — Foundation | PR 1 | DB schema (10 tables + migrations), config, enums, projects + criteria API | ✅ Merged |
| 7.2 — Search pipeline | PR 2 | Search runs, query translation, WebSocket progress, screening preview | ✅ Merged |
| 7.3 — Screening pipeline | PR 3 | Chunked Celery screening, resumable runs, tombstones | ✅ Merged |
| 8 — Upload, dedup, export | PR 4 | File parsers, deduplication, export formats incl. PRISMA-S | ✅ Merged |
| 8.1 — Reporting schema patch | PR 4b | upload_records reporting fields, screening_runs reviewer fields, preview endpoint hardening | ✅ Merged |

### App frontend (`apps/litprism-app/frontend/`)

| Session | PR | What landed | Status |
|---------|-----|------------|--------|
| 9.1 — Frontend foundation + project management | PR 5a | Scaffold, dashboard, new project wizard, project overview, step indicator, guide panel | ✅ Merged |
| 9.2 — Frontend search + upload | PR 5b | Search builder, scope preview, WebSocket progress, upload panel, PRISMA live view | ✅ Merged |
| fix/search-page-ux — Search page UX patch | PR 21+22 | canonicalQuery rename, query mode labels, button states, 429 handling, sources fix | ✅ Merged |
| fix/csv-parser — CSV upload parser fix + dry run | PR fix2 | BOM fix, PubMed CSV column mapping, author parsing, dry_run preview endpoint, .txt MEDLINE format | ✅ Merged |
| 10.1 — Article list | PR 6a | Article list view, sidebar navigation, data quality summary for uploads | ✅ Merged |
| 10.2 — Criteria editor | PR 6b | Inclusion/exclusion criteria, versioning, version history | ✅ Merged |
| 10.3 — Screening setup + progress | PR 6c | Configure run, live progress, decision breakdown, cancel/resume | ✅ Merged |
| 10.4 — Results + export | PR 6d | Results table, decision detail panel, override, export all formats | ✅ Merged |
| fix/screening-sidebar | PR fix3 | Criteria above Screen, flat run list, cancelled run resume, 220px collapsible sidebar | ✅ Merged |
| 11 — Abstract enrichment | PR 7 | PubMed/DOI/title enrichment pipeline, Celery task, quality banner progress | ✅ Merged |
| 12 — Backend tests | PR 8 | Parser tests, API tests, enrichment tests, dedup tests, CI integration | ✅ Merged |
| 13 — PRISMA-S .docx + integration tests | PR 9 | Formatted PRISMA-S Word document, real-API integration test suite | ✅ Merged |
| 14 — Full-text retrieval | PR 10 | PMC OA + Unpaywall retrieval pipeline, pdfplumber extraction, retrieval status UI | ✅ Merged |
| fix/screening-errors | PR 11 | Tombstones write decision="error"; Failed tab in results; retry-failed endpoint + banner | ✅ Merged |
| 15 — Full-text screening | PR 12 | Wire fulltext_text into screener, fulltext-run endpoint, PRISMA Eligibility row | ✅ Merged |
| 16.1 — Auth backend | PR 13 | Supabase JWT verification, users table, project ownership, member-only routes, WebSocket auth, `/me` | ✅ Merged |
| 16.2 — Login frontend | PR 14 | Supabase client, anonymous guest sessions, Google/GitHub linking, token on all requests, guest claim flow | ✅ Merged |
| 16.3 — Guest limits + credits | PR 15 | Credit ledger, monthly free credits, global daily cap, guest caps, member-only UI | ⏸ Not scheduled — 17.x/18.x must not depend on it |
| 17.1 — UI foundation | PR 93 | Design tokens + shadcn theme, Inter, shared components, ConfirmDialog | ✅ Merged |
| 17.2 — App shell + workflow order | PR 94 | TopNav, 5-step sidebar, phone tab bar, criteria-before-search order | ✅ Built (PR #94) |
| 17.3 — Start pages | PR 95 | Sign in, dashboard, 3-step new-review wizard, overview | ✅ Built (PR #95) |
| 17.4 — Find pages | — | Search builder, search progress, upload check, articles | ✅ Built (PR #96) |
| 17.5a — Criteria + screening + results | — | Criteria editor + versions diff, screening setup/progress, results with keyboard review | ✅ Built (PR #97) |
| 17.5b — Full text + report pages | — | Full text, PRISMA, export, labels, all states, legacy CSS removed | ✅ Built (PR #98) |
| 18.1 — Audit trail | — | activity_events, prompt version, overridden_by, Activity page, audit CSV | ✅ Built (PR #99) |
| 18.2 — Full-text reasons | — | Required exclusion reason, not-retrievable, PRISMA reasons | ✅ Built (PR #100) |
| 18.3 — Upload source details | — | Database, platform, date searched, string for PRISMA-S | ✅ Built (PR #101) |
| 18.4 — Calibrate | — | Saved pilot sample, user's call first, kappa | ✅ Built (PR #102) |
| 18.5 — Spot-check | — | Random sample of model excludes, verdicts, miss-rate estimate | ✅ Built (PR #103) |
| 18.6 — Reporting AI use | — | PRISMA automation/human split, methods text, readiness checklist | ✅ Built (PR #104) |
| fix/ui-redesign-review | — | Review findings on PR #105: full-text eligibility (include + uncertain), calibration errors, 5,000 cap, stale criteria, abstract exclude, dates, complete event | ✅ Built (PR #106) |
| infra/server | — | Backend moves from Azure to one Linux server (Oracle Cloud Always Free A1; Hetzner fallback): Docker Compose (API, worker, Redis, Caddy), cloud-init, Deploy to server workflow, DEPLOY.md | ✅ Built (PR #107) |
| feat/sample-review | — | One-click sample review: no file downloads; creates a review with the 150 records and criteria, a guide on its Overview, and one-click compare with the authors' decisions | ✅ Built (PR #109) |
| fix/screening-runs | — | Duplicate screening from overlapping runs: one result per article (unique index + cleanup), one active run per stage, Retry failed reuses the run, watchdog sees scheduled retries, capped progress, review-wide tiles | ✅ Built (PR #110) |
| fix/screening-reliability | — | Retry every transient LLM failure (6 tries, jitter), one chunk at a time per run, one automatic second pass in the same run, seed/temperature for repeatable answers (Gemini 3 keeps 1.0), benchmark on the same path | ✅ Built (PR #111) |
| feat/screening-variants | — | Compare screening strategies on the benchmarks (baseline, two-pass, per-criterion, few-shot; any model): strategy runs, compare table, workflow report; reviews unchanged | ✅ Built (PR #112) |
| feat/screening-escalation | — | Benchmark strategies that send unsure records (uncertain, low-confidence excludes, two-pass disagreements) to a stronger model; compare table column | ✅ Built (PR #113) |
| feat/notifications | — | In-app bell and email (Resend) when screening, full text or benchmark tasks finish; notification settings; live status kept | ✅ Built (PR #114) |
| feat/batch-screening | — | Batch mode with Gemini Batch API (cheaper, within 24 h): submit, 5-min poller, live second pass for failures, status card, cancel, notify on done | ✅ Built (PR #115) |
| feat/running-tasks | — | "Running now" in the notification bell: every running task across reviews (screening, batch, benchmark, full text, search) with progress, ETA and status; ring on the bell | ✅ Built (PR #116) |
| fix/daily-quota | — | Daily AI limit (Gemini free tier 500/day): stop retrying, pause the run with "continues at 09:00", resume automatically, Try now, notify; stale benchmark task stops; daily call counter and pre-run warning | ✅ Built (PR #117) |
| fix/slow-model-runs | — | Benchmark runs time out only after 30 min without progress (not 30 min after start), so slow models like Gemma 4 can finish; task stops when marked failed | ✅ Built (PR #118) |
| fix/rate-pacing | — | Pace AI calls per model under the requests-per-minute limit (shared Redis window across reviews, benchmarks, retries; LLM_RPM / LLM_RPM_LIMITS; default 10 for Gemini), time estimate before a run | ✅ Built (PR #119) |
| fix/model-timeouts-repeats | — | Per-model call time limit (180 s for Gemma/Pro thinking models, 90 s Gemini; env overrides), retry a timeout once; benchmark runs repeated 1–5 times with mean (min–max) and "missed in some passes" | ✅ Built (PR #120) |
| feat/criteria-check | — | Criteria check: one AI call finds ambiguous/overlapping/uncheckable criteria, asks a plain question with rewrite options, saves the chosen wording as a new criteria version; hint before first screening; read-only on benchmarks | ✅ Built (PR #121) |
| feat/benchmark-criteria | — | Benchmark runs with reworded criteria (variants): editor + check, run with a variant, Compare row per variant with diff; CLI `--criteria-file` | 🚧 Building (started 2027-01-01 21:30Z) |
---


## Session specs

Read only the current session's doc; older ones describe superseded states.

| Session | Document | Branch |
|---------|----------|--------|
| 7.1 | `docs/litprism-session7.1-foundation.md` | `feat/app-backend` |
| 7.2 | `docs/litprism-session7.2-search-pipeline.md` | `feat/app-backend` |
| 7.3 | `docs/litprism-session7.3-screening-pipeline.md` | `feat/app-backend` |
| 8 | `docs/litprism-session8-upload-dedup-export.md` | `feat/app-backend-upload` |
| 8.1 | `docs/litprism-session8.1-schema-patch.md` | `feat/app-backend-reporting-schema` |
| 9.1 | `docs/litprism-session9.1-frontend-foundation.md` | `feat/app-frontend` |
| 9.2 | `docs/litprism-session9.2-frontend-search-upload.md` | `feat/app-frontend` |
| fix/search | `docs/litprism-fix-search-page-ux.md` | `fix/search-page-ux` |
| fix/csv | `docs/litprism-fix-csv-parser.md` | `fix/csv-parser` |
| 10.1 | `docs/litprism-session10.1-article-list.md` | `feat/app-session-10` |
| 10.2 | `docs/litprism-session10.2-criteria-editor.md` | `feat/app-session-10` |
| 10.3 | `docs/litprism-session10.3-screening-progress.md` | `feat/app-session-10` |
| 10.4 | `docs/litprism-session10.4-results-export.md` | `feat/app-session-10` |
| fix/sidebar | `docs/litprism-fix-screening-sidebar.md` | `fix/screening-sidebar` |
| 11 | `docs/litprism-session11-abstract-enrichment.md` | `feat/abstract-enrichment` |
| 12 | `docs/litprism-session12-backend-tests.md` | `feat/backend-tests` |
| 13 | `docs/litprism-session13-prisma-docx-integration-tests.md` | `feat/prisma-docx-integration-tests` |
| 14 | `docs/litprism-session14-fulltext-retrieval.md` | `feat/fulltext-retrieval` |
| fix/screening-errors | `docs/litprism-fix-screening-errors.md` | `fix/screening-errors` |
| 15 | `docs/litprism-session15-fulltext-screening.md` | `feat/fulltext-screening` |
| 16.1 | `docs/litprism-session16.1-auth-backend.md` | `feat/auth-backend` |
| 16.2 | `docs/litprism-session16.2-auth-frontend.md` | `feat/auth-frontend` |
| 16.3 | `docs/litprism-session16.3-tiers-credits.md` | `feat/tiers-credits` |
| UI brief (17.x/18.x) | `docs/litprism-ui-redesign.md` — read with every 17.x/18.x spec | — |
| 17.1 | `docs/litprism-session17.1-ui-foundation.md` | `feat/ui-foundation` |
| 17.2 | `docs/litprism-session17.2-ui-shell.md` | `feat/ui-shell` |
| 17.3 | `docs/litprism-session17.3-ui-start.md` | `feat/ui-start` |
| 17.4 | `docs/litprism-session17.4-ui-find.md` | `feat/ui-find` |
| 17.5a | `docs/litprism-session17.5-ui-screen-report.md` (criteria, screening, results) | `feat/ui-screen` |
| 17.5b | `docs/litprism-session17.5-ui-screen-report.md` (full text, PRISMA, export, labels, states, cleanup) | `feat/ui-report` |
| 18.1 | `docs/litprism-session18.1-audit-log.md` | `feat/audit-log` |
| 18.2 | `docs/litprism-session18.2-fulltext-reasons.md` | `feat/fulltext-reasons` |
| 18.3 | `docs/litprism-session18.3-upload-prisma-s.md` | `feat/upload-prisma-s` |
| 18.4 | `docs/litprism-session18.4-calibrate.md` | `feat/calibrate` |
| 18.5 | `docs/litprism-session18.5-spot-check.md` | `feat/spot-check` |
| 18.6 | `docs/litprism-session18.6-reporting-ai.md` | `feat/reporting-ai` |
| fix/ui-redesign-review | `docs/litprism-fix-ui-redesign-review.md` | `fix/ui-redesign-review` |
| infra/server | `docs/litprism-infra-server.md` | `infra/server` |
| feat/sample-review | `docs/litprism-feat-sample-review.md` | `feat/sample-review` |
| fix/screening-runs | `docs/litprism-fix-screening-runs.md` | `fix/screening-runs` |
| fix/screening-reliability | `docs/litprism-fix-screening-reliability.md` | `fix/screening-reliability` |
| feat/screening-variants | `docs/litprism-feat-screening-variants.md` | `feat/screening-variants` |
| feat/screening-escalation | `docs/litprism-feat-screening-escalation.md` | `feat/screening-escalation` |
| feat/notifications | `docs/litprism-feat-notifications.md` | `feat/notifications` |
| feat/batch-screening | `docs/litprism-feat-batch-screening.md` | `feat/batch-screening` |
| feat/running-tasks | `docs/litprism-feat-running-tasks.md` | `feat/running-tasks` |
| fix/daily-quota | `docs/litprism-fix-daily-quota.md` | `fix/daily-quota` |
| fix/slow-model-runs | `docs/litprism-fix-slow-model-runs.md` | `fix/slow-model-runs` |
| fix/rate-pacing | `docs/litprism-fix-rate-pacing.md` | `fix/rate-pacing` |
| fix/model-timeouts-repeats | `docs/litprism-fix-model-timeouts-repeats.md` | `fix/model-timeouts-repeats` |
| feat/criteria-check | `docs/litprism-feat-criteria-check.md` | `feat/criteria-check` |
| feat/benchmark-criteria | `docs/litprism-feat-benchmark-criteria.md` | `feat/benchmark-criteria` |
