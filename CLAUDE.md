# CLAUDE.md — LitPrism

LitPrism is a systematic-review automation platform: search → screen → report. It is a
**uv workspace** of packages published separately to PyPI, plus a web app.

```
packages/
  litprism-pubmed/  litprism-europepmc/  litprism-semanticscholar/  litprism-crossref/
  litprism-screen/            # LLM screening with grounded quotes
apps/litprism-app/
  backend/                    # FastAPI, async SQLAlchemy, Celery, Alembic
  frontend/                   # Vite, React 19, TypeScript strict, Tailwind v4, shadcn/ui
```

## Where to find things

| Need | Look at |
|---|---|
| What's built, what's next, each session's spec and branch | `docs/STATUS.md` |
| UI redesign (Sessions 17.x/18.x): decisions, tokens, screen map | `docs/litprism-ui-redesign.md` |
| Implement a session, feature or fix | skill `implement` |
| Run tests / write tests | skill `test` |
| Build, lint, run the stack locally | skill `build` |
| Commit, PR, merge, deploy, publish | skill `release`; deploy details in `apps/litprism-app/DEPLOY.md` |
| Working unattended (cloud session, "autonomous") | skill `cloud-session` — **load it first** |
| DB schema | `backend/db/models.py` (all models in one file) |
| API routes | `grep -rn "@router" apps/litprism-app/backend/api` |
| API shapes | `backend/api/schemas.py` ↔ `frontend/src/lib/types.ts` |

## Architecture rules (do not change)

**Backend**
- Async SQLAlchemy everywhere (`create_async_engine` + `AsyncSession`), including Alembic `env.py`.
- All Pydantic schemas in `api/schemas.py`; all ORM models in `db/models.py`; new columns via
  an Alembic migration.
- UUID string primary keys, generated in Python (`str(uuid.uuid4())`).
- `ReviewType` lives in `enums.py` — never import it from `litprism.screen` (sole exception:
  `api/screening.py` passing it into the screen package).
- `BackgroundTasks` for search; Celery only for long-running, resumable work (screening,
  enrichment, full text).
- Criteria are versioned: `POST /criteria` supersedes the active row and never deletes;
  `screening_results.criteria_id` drives stale detection.
- Screening resumes only via `get_unscreened_articles()`; tombstone results (`decision="error"`)
  stop persistent failures being re-queued.
- Auth: Supabase tokens verified in `services/auth.py`; `users` keyed by token `sub`;
  `projects.owner_id`. Every `/projects/{id}/…` route depends on `get_owned_project` (404 for
  strangers); costly routes also on `require_member` (403 for guests). WebSocket authenticates
  with a first message `{"token": …}` (close 4401). `tests/test_auth.py` fails if a route skips
  the check. Local dev: `AUTH_DISABLED=true`.
- WebSocket progress is project-scoped through `ConnectionManager`
  (`connect` / `disconnect` / `broadcast(project_id, data)`).

**Frontend**
- All API calls through `src/lib/api.ts` — never raw `fetch` in components.
- All types in `src/lib/types.ts`, mirroring backend schemas field for field.
- One hook file per resource in `src/hooks/` (TanStack Query v5: `useQuery` reads,
  `useMutation` writes). WebSockets only inside hooks.
- `src/components/ui/` is shadcn/ui, added with the CLI — never hand-edited.
- Client state in Zustand (`src/store/`); routing with React Router v7; icons from lucide-react.
- Env: `VITE_API_URL`, `VITE_WS_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.

## How to work

**Interactive sessions** (the developer is at the keyboard):
- Complete **one file at a time**; after each, say what changed and **stop** until the
  developer says "continue" or "next".
- If unsure, ask rather than assume. If a task fails, show the error and wait.
- Write commit messages but **don't run `git commit` / `git push`** unless asked in this session.

**Cloud sessions / autonomous runs:** follow the `cloud-session` skill instead of the three
rules above.

**Always**
- After editing any Python file: `uv run ruff check <file> && uv run ruff format <file>`
  (line length 100; rules E/F/I/UP/B/SIM; use `str | None`, `datetime.UTC`). Don't batch it.
- Branch from `dev` (`feat/<name>` or `fix/<name>`); one logical change per commit; stage
  specific files only — never `git add -A` or `git add .`; no `Co-Authored-By` trailer.

Commit format:
```
feat(app-backend): Session 7.3 — chunked resumable screening pipeline
fix(criteria): handle missing superseded_at on first version
test(pipeline): add fixture for multi-source search mock
```

## Testing rules
- Unit tests never touch the network, a real DB, Celery or an LLM: in-memory SQLite with
  `get_db` overridden in `conftest.py`; `AsyncMock` source clients; mock
  `screen_coordinator.delay` and `Screener.from_env`.
- Real-API tests live in `tests/integration/`, are marked `@pytest.mark.integration` and are
  skipped by default.
- `asyncio_mode = "auto"` — no `@pytest.mark.asyncio`.

## Quick commands
```bash
uv sync --all-packages                                   # setup (Python ≥3.12, uv, Redis)
cd apps/litprism-app/backend && uv run pytest tests/ -q  # backend tests
cd apps/litprism-app/frontend && npm run build           # frontend type-check + build
```
Everything else (dev stack, migrations, workers): skill `build`.
