# CLAUDE.md — LitPrism development guide for Claude Code

## Project overview

LitPrism is a systematic-review automation platform: search → screen → export.
It is a **uv workspace** of independently-installable packages under `packages/`
and a web app under `apps/`. Each package is published separately to PyPI.

```
packages/
  litprism-pubmed/            # PubMed / MEDLINE client (complete)
  litprism-europepmc/         # Europe PMC client (complete)
  litprism-semanticscholar/   # Semantic Scholar client (complete)
  litprism-crossref/          # Crossref enrichment client (complete)
  litprism-screen/            # LLM screening with grounding (complete)
apps/
  litprism-app/               # FastAPI backend + React frontend
    backend/                  # Python — FastAPI, SQLAlchemy, Celery
    frontend/                 # React — Vite + React 18 + TypeScript
```

---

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
| 17.1 — UI foundation | — | Design tokens + shadcn theme, Inter, shared components, ConfirmDialog | ⏳ Next |
| 17.2 — App shell + workflow order | — | TopNav, 5-step sidebar, phone tab bar, criteria-before-search order | ⏳ After 17.1 |
| 17.3 — Start pages | — | Sign in, dashboard, 3-step new-review wizard, overview | ⏳ |
| 17.4 — Find pages | — | Search builder, search progress, upload check, articles | ⏳ |
| 17.5 — Screen + report pages | — | Criteria, screening, results, full text, PRISMA, export, labels, all states, legacy CSS removed | ⏳ |
| 18.1 — Audit trail | — | activity_events, prompt version, overridden_by, Activity page, audit CSV | ⏳ |
| 18.2 — Full-text reasons | — | Required exclusion reason, not-retrievable, PRISMA reasons | ⏳ |
| 18.3 — Upload source details | — | Database, platform, date searched, string for PRISMA-S | ⏳ |
| 18.4 — Calibrate | — | Saved pilot sample, user's call first, kappa | ⏳ |
| 18.5 — Spot-check | — | Random sample of model excludes, verdicts, miss-rate estimate | ⏳ |
| 18.6 — Reporting AI use | — | PRISMA automation/human split, methods text, readiness checklist | ⏳ |
---

## Session specs

Each session has a dedicated reference document. Pass only the current session's
doc to Claude Code — do not pass previous sessions' docs.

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
| 17.5 | `docs/litprism-session17.5-ui-screen-report.md` | `feat/ui-screen-report` |
| 18.1 | `docs/litprism-session18.1-audit-log.md` | `feat/audit-log` |
| 18.2 | `docs/litprism-session18.2-fulltext-reasons.md` | `feat/fulltext-reasons` |
| 18.3 | `docs/litprism-session18.3-upload-prisma-s.md` | `feat/upload-prisma-s` |
| 18.4 | `docs/litprism-session18.4-calibrate.md` | `feat/calibrate` |
| 18.5 | `docs/litprism-session18.5-spot-check.md` | `feat/spot-check` |
| 18.6 | `docs/litprism-session18.6-reporting-ai.md` | `feat/reporting-ai` |

---

## App backend — architecture overview

```
apps/litprism-app/backend/
├── main.py              # FastAPI app, lifespan, CORS, routers, ConnectionManager
├── config.py            # pydantic-settings — Settings singleton, reads .env
├── dependencies.py      # FastAPI Depends() factories: get_db, get_settings, get_ws_manager
├── enums.py             # ReviewType — canonical enum for the app (NOT from litprism.screen)
│
├── api/
│   ├── schemas.py       # ALL Pydantic request/response models — one file, all sessions
│   ├── projects.py      # ✅ POST/GET/PATCH/DELETE /projects
│   ├── criteria.py      # ✅ Versioned criteria CRUD + stale-count
│   ├── search.py        # ✅ Search run lifecycle + WebSocket
│   ├── screening.py     # ✅ Preview endpoint + Celery run routes
│   ├── upload.py        # ⏳ Session 8
│   ├── export.py        # ⏳ Session 8
│   └── chat.py          # stub
│
├── db/
│   ├── engine.py        # create_async_engine, AsyncSession, get_db()
│   ├── models.py        # ALL SQLAlchemy ORM models — full schema
│   └── migrations/      # Alembic — single initial migration + subsequent patches
│
├── services/
│   ├── pipeline.py      # ✅ run_search() — multi-source async orchestration
│   ├── screening.py     # ✅ get_unscreened_articles(), write_tombstone()
│   ├── query_builder.py # ✅ PICO → PubMed query string
│   ├── query_translator.py # ✅ PubMed → per-source syntax
│   ├── filter_translator.py # ✅ SearchFilters → per-source params
│   ├── dedup.py         # ⏳ Session 8
│   ├── export.py        # ⏳ Session 8
│   └── parsers/         # ⏳ Session 8 — nbib, ris, bib, csv_xlsx, pdf
│
└── tasks/
    └── screening.py     # ✅ screen_coordinator + screen_chunk Celery tasks
```

### Key architecture decisions (do not change these)

- **Async SQLAlchemy throughout** — `create_async_engine` + `AsyncSession` everywhere,
  including Alembic `env.py`
- **`ReviewType` in `enums.py`** — never import from `litprism.screen`; the one exception
  is `api/screening.py` which passes it to the screen package interface only
- **All Pydantic schemas in `api/schemas.py`** — one file, never scattered per route
- **All ORM models in `db/models.py`** — full schema from day one; add columns via migrations
- **UUIDs as all PKs** — string type, generated in Python with `str(uuid.uuid4())`
- **`BackgroundTasks` for search** — Celery only for screening (long-running, resumable)
- **Criteria versioning** — `POST /criteria` supersedes active row, never deletes; old rows
  are the audit trail; `screening_results` has `criteria_id` FK for stale detection
- **Screening resumability** — `get_unscreened_articles()` is the only resume cursor;
  tombstone `ScreeningResult` rows prevent re-queuing of persistent failures
- **Auth (Session 16)** — Supabase access tokens verified in `services/auth.py`; `users`
  table keyed by the token `sub`; `projects.owner_id`. Every `/projects/{id}/…` route sits
  behind `get_owned_project` (404 for strangers), costly routes also behind `require_member`
  (403 for guests). Local dev: `AUTH_DISABLED=true`. The WebSocket authenticates with a
  first message `{"token": …}` (close code 4401 on failure). Tests: `client`,
  `other_client`, `guest_client` fixtures; `tests/test_auth.py` fails if a route skips the check
- **WebSocket progress** — `ConnectionManager` is project-scoped:
  `connect(project_id, ws)`, `disconnect(project_id, ws)`, `broadcast(project_id, data)`

---

## App backend — database schema summary

All 10 tables defined in initial migration plus `duplicate_title` patch (Session 8):

```
projects            — id, name, description, research_question, review_type, created_at
search_runs         — id, project_id, query_*, filters, status, locked_at, completed_at, review_type
source_queries      — id, search_run_id, source, interface, query_string, filters_*, searched_at, result_count
upload_records      — id, search_run_id, project_id, filename, format, uploaded_at, record_count
articles            — id, project_id, search_run_id, pmid, doi, title, abstract, authors, ...
deduplication_log   — id, project_id, kept_article_id, match_type, similarity_score, duplicate_title
criteria            — id, project_id, version, inclusion, exclusion, uncertain_threshold,
                      created_at, superseded_at  [UNIQUE(project_id, version)]
screening_results   — id, article_id, project_id, criteria_id, stage, decision, confidence,
                      reasoning, criteria_hits, model_*, human_*, screened_at, overridden_at
screening_runs      — id, project_id, criteria_id, stage, status, total_articles,
                      screened_count, error_count, chunk_size, created_at, started_at,
                      completed_at, resumed_at
chat_messages       — id, project_id, role, content, context_snapshot, created_at
```

---

## App backend — API surface summary

```
# Current user (all routes below need `Authorization: Bearer <Supabase token>`)
GET    /me

# Projects
POST   /projects
GET    /projects
GET    /projects/{id}
PATCH  /projects/{id}
DELETE /projects/{id}

# Criteria (versioned)
POST   /projects/{id}/criteria
GET    /projects/{id}/criteria              # active version only
GET    /projects/{id}/criteria/history     # all versions
GET    /projects/{id}/criteria/{version}
GET    /projects/{id}/screening/stale-count

# Search
POST   /projects/{id}/search-runs
GET    /projects/{id}/search-runs
GET    /projects/{id}/search-runs/{run_id}
PATCH  /projects/{id}/search-runs/{run_id}  # draft only
POST   /projects/{id}/search-runs/{run_id}/execute
GET    /projects/{id}/search-runs/{run_id}/articles
WS     /ws/{project_id}

# Screening preview (sync, ≤10 articles, no DB writes)
POST   /projects/{id}/screening/preview

# Screening pipeline (Celery)
POST   /projects/{id}/screening/run        # create or resume
GET    /projects/{id}/screening/runs
GET    /projects/{id}/screening/runs/{run_id}
POST   /projects/{id}/screening/runs/{run_id}/resume
POST   /projects/{id}/screening/runs/{run_id}/cancel

# Upload (Session 8)
POST   /projects/{id}/upload
GET    /projects/{id}/uploads

# Export (Session 8)
GET    /projects/{id}/export/{fmt}         # ris|nbib|csv|json|asreview|prisma-s
                                           # ?decision=include|exclude|uncertain
GET    /projects/{id}/prisma-counts        # PRISMA 2020 flow counts (active criteria)
```

---

## App frontend — architecture overview

```
apps/litprism-app/frontend/src/
├── lib/
│   ├── api.ts        # typed fetch wrapper — all API calls go here
│   ├── types.ts      # TypeScript interfaces mirroring backend schemas
│   └── utils.ts      # cn(), formatDate(), formatCount()
├── hooks/            # one file per resource, TanStack Query v5
│   ├── useProjects.ts
│   ├── useSearchRuns.ts
│   ├── useUpload.ts
│   ├── useArticles.ts
│   └── useSearchProgress.ts  # WebSocket hook
├── components/
│   ├── ui/           # shadcn/ui components (auto-generated, do not edit)
│   ├── layout/       # AppLayout, TopNav, ProjectSidebar
│   ├── projects/     # ProjectCard, ProjectGrid, NewProjectForm
│   ├── search/       # SearchBuilder, PICOForm, FilterPanel, SearchProgress
│   ├── upload/       # UploadPanel, UploadDropzone, UploadHistory
│   └── common/       # StepIndicator, StatCard, ErrorBoundary
└── pages/            # one file per route
```

### Frontend architecture decisions (do not change)

- **All API calls through `src/lib/api.ts`** — never raw `fetch` in components
- **All types in `src/lib/types.ts`** — mirror backend Pydantic schemas exactly
- **Hook pattern** — one hook file per resource, `useQuery` for reads, `useMutation` for writes
- **shadcn/ui components in `src/components/ui/`** — installed via CLI, not manually written
- **WebSocket in `useSearchProgress` hook** — never raw WebSocket in components
- **Environment variables** — `VITE_API_URL` and `VITE_WS_URL` in `.env.local`

### Frontend tech stack

| Concern | Choice |
|---------|--------|
| Framework | Vite + React 18 |
| Language | TypeScript strict mode |
| Styling | Tailwind CSS v4 |
| Components | shadcn/ui |
| Server state | TanStack Query v5 |
| Client state | Zustand |
| Routing | React Router v7 |
| Icons | lucide-react |

Interactive sessions only (cloud sessions follow "Cloud sessions" below):

- Complete **ONE file at a time**
- After each file, describe what changed and **STOP**
- Do not proceed unless the developer says "continue" or "next"
- If unsure about anything, **ask rather than assume**
- If a task fails, show the error and wait for instructions

---

## Cloud sessions (autonomous mode)

These rules apply when Claude Code runs as a **cloud session** (claude.ai/code, remote/background
agent) or the prompt says "autonomous". The developer is away and tests on the PR's Vercel preview.
They **replace** the interactive rules ("one file at a time, STOP", "never commit or push") for
that session only. Everything else in this file still applies.

1. **Scope:** one session spec per run (e.g. `docs/litprism-session17.1-ui-foundation.md`), plus
   `docs/litprism-ui-redesign.md` for 17.x/18.x. Mockup: https://claude.ai/artifact/VnHBzaTExr3hAW6iTMSdmH
2. **Setup:** `uv sync --all-packages`; `cd apps/litprism-app/frontend && npm ci`. Unit tests need
   no Redis, Postgres, network or API keys.
3. **Branch:** `git fetch origin && git checkout -b <spec branch> origin/dev`. If the branch exists
   on origin, continue it instead.
4. **Work the whole spec without stopping.** Lint every Python file after editing it (Ruff
   section). Commit in logical steps (format below), staging specific files only.
5. **Before the PR, all must pass:** backend `uv run ruff check .`, `uv run ruff format --check .`,
   `uv run pytest tests/ -q` (from `apps/litprism-app/backend`); frontend `npm run build`,
   `npm run lint` (and `npm test` once it exists). Fix failures; never skip or delete a test to pass.
6. **Push and open a PR into `dev`** with `gh pr create --base dev`. PR body: summary, spec link,
   **"How to test on the preview"** (numbered end-user clicks, copied/adapted from the spec),
   checks run, anything deferred or uncertain. Note whether the backend must be deployed to test.
7. **Never:** merge a PR, push to `dev` or `main`, force-push a branch you didn't create, change
   CI/deploy workflows unless the spec says so, add secrets, or run Deploy to Azure.
8. **Blocked or unsure** (spec contradicts code, a decision is the developer's): make the safest
   reasonable choice, write it under **"Questions for the developer"** in the PR body, and open the
   PR as a draft if the choice is risky.
9. **Review comments:** when asked to address PR comments, push fixes to the same branch and reply
   to each comment.
10. When the PR is opened, update that session's row in the Build status table to
    `🔍 PR open` in the same branch.

---

## Setup

```bash
# Requires Python >=3.12, uv, and Redis
curl -LsSf https://astral.sh/uv/install.sh | sh
brew install redis
brew services start redis

git clone https://github.com/litprism-oss/litprism.git
cd litprism
uv sync --all-packages
cp apps/litprism-app/.env.example apps/litprism-app/.env
# Edit .env with your keys

cd apps/litprism-app/backend
alembic upgrade head
```

## Daily commands

```bash
# Packages — lint/test
uv run --package litprism-pubmed ruff check packages/litprism-pubmed/
uv run pytest packages/litprism-pubmed/tests/ -v

# App backend — lint/test
cd apps/litprism-app/backend
uv run ruff check .
uv run ruff format --check .
uv run pytest tests/ -v

# Run backend dev server
uv run uvicorn main:app --reload --port 8000

# Run Celery worker
uv run celery -A tasks.screening worker --loglevel=info

# Alembic
alembic upgrade head
alembic revision --autogenerate -m "description"
```

---

## Ruff — run after every file edit

```bash
uv run ruff check  <path/to/file.py>
uv run ruff format <path/to/file.py>
```

Do not batch lint at the end of a task. Fix violations at the point of writing.

Ruff config (root `pyproject.toml`): line-length 100, rules E/F/I/UP/B/SIM.

Common violations:
- **I001** — unsorted imports (stdlib → third-party → first-party)
- **SIM102** — nested `if` → combine with `and`
- **UP** — modern syntax: `str | None` not `Optional[str]`, `X | Y` not `Union[X, Y]`
- **UP017** — `datetime.UTC` not `datetime.timezone.utc` (Python 3.11+)

---

## Testing rules

### Packages

| Tier | Location | When |
|------|----------|------|
| Unit (mocked) | `tests/` | Always — CI runs these |
| Integration (real API) | `tests/integration/` | Manually, needs network + keys |

- Unit tests must never hit the real network
- Integration tests marked `@pytest.mark.integration`, skipped by default
- `asyncio_mode = "auto"` — no `@pytest.mark.asyncio` decorators needed

### App backend

- In-memory SQLite (`sqlite+aiosqlite:///:memory:`) for all unit tests
- `get_db` dependency overridden in `conftest.py` — no real DB needed
- Mock all source clients with `AsyncMock` — no real API calls
- Mock `screen_coordinator.delay` — no real Celery dispatch
- Mock `Screener.from_env` — no real LLM calls

---

## Git workflow

- Branch from `dev`: `git checkout -b feat/<name>`
- One logical change per commit
- Write commit messages but **never run `git commit` or `git push`** — developer does that
  (exception: cloud sessions, see "Cloud sessions (autonomous mode)")
- Stage specific files only — never `git add -A` or `git add .`

Commit format:
```
feat(app-backend): Session 7.1 — foundation, DB models, projects + criteria API
feat(app-backend): Session 7.2 — search pipeline + screening preview
feat(app-backend): Session 7.3 — chunked resumable screening pipeline
feat(app-backend): Session 8 — upload parsers, dedup, export
fix(criteria): handle missing superseded_at on first version
test(pipeline): add fixture for multi-source search mock
```

---

## Specification

The canonical full spec is `docs/litprism-spec-v7.md`.

Session-specific build docs (use these when starting a new session):

| Document | Covers |
|----------|--------|
| `docs/litprism-session7.1-foundation.md` | DB models, config, projects, criteria API |
| `docs/litprism-session7.2-search-pipeline.md` | Search pipeline, preview endpoint |
| `docs/litprism-session7.3-screening-pipeline.md` | Celery screening, resume logic |
| `docs/litprism-session8-upload-dedup-export.md` | Parsers, dedup, export |
| `docs/litprism-session8.1-schema-patch.md` | Reporting schema + search preview endpoint |
| `docs/litprism-session9.1-frontend-foundation.md` | React scaffold, types, hooks, layout, dashboard, project management |
| `docs/litprism-session9.2-frontend-search-upload.md` | Search builder, scope preview, WebSocket, upload panel |

Key spec sections for reference:

| Section | Content |
|---------|---------|
| §2 | Upload formats — extensions and sources |
| §3 | ReviewType enum values |
| §7 | FilterTranslator per source, PRISMA-S filter recording |
| §8 | Pagination — search_iter() async generator, per-source mechanics |
| §9 | Shared Article model — field names |
| §11 | QueryTranslator regex patterns |
| §12 | SearchRun, SourceQuery, UploadRecord models |
| §13 | LLM provider config |
| §14 | Screening logic — litprism-screen package interface |
| §16 | Full DB schema |
| §17 | Export formats |
| §18 | Dev setup, .env.example |