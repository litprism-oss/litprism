---
name: cloud-session
description: Rules for running a LitPrism build session unattended — in a Claude Code cloud session (claude.ai/code, remote or background agent) or whenever the prompt says "cloud-session mode", "autonomous", "while I'm away" or "open a PR when done", "autopilot". Covers setup, branching, working the whole spec without stopping, required checks, committing, pushing, opening the PR into dev with "How to test on the preview", and what never to do. Load it before the first edit of any unattended run, together with the implement skill.
---

# Cloud session (autonomous mode)

The developer is away and will test your work as an end user on the PR's Vercel preview.
These rules **replace** CLAUDE.md's interactive rules ("one file at a time, STOP"; "never
commit or push") for this run only. Everything else in CLAUDE.md still applies, and the
`implement`, `test` and `build` skills describe how to do the work itself.

## 1. Scope
One session spec per run, e.g. `docs/litprism-session17.1-ui-foundation.md`. For 17.x/18.x also
read `docs/litprism-ui-redesign.md` (decisions, tokens, screen map, definition of done). The
mockup canvas is linked from it; you may not be able to open it, and the specs are written to
be enough without it.

## 2. Setup
```bash
uv sync --all-packages
(cd apps/litprism-app/frontend && npm ci)
```
Unit tests need no Redis, Postgres, network or API keys.

## 3. Branch
```bash
git fetch origin
git checkout -b <branch from docs/STATUS.md> origin/dev   # or continue it if it exists on origin
```

## 4. Work the whole spec without stopping
- Lint each Python file right after editing it (`uv run ruff check <file> && uv run ruff format <file>`
  from `apps/litprism-app/backend`).
- Commit in logical steps, staging specific files only, in the CLAUDE.md commit format.
  No `Co-Authored-By` trailer.

## 5. Checks — all must pass before the PR
```bash
# ruff on the Python files this branch changed (some old files, e.g. Alembic migrations, fail
# repo-wide ruff; don't reformat files you didn't otherwise touch)
git diff --name-only --diff-filter=d origin/<base>...HEAD -- '*.py' | xargs -r uv run ruff check
git diff --name-only --diff-filter=d origin/<base>...HEAD -- '*.py' | xargs -r uv run ruff format --check
cd apps/litprism-app/backend && uv run pytest tests/ -q
cd apps/litprism-app/frontend && npm run build && npm run lint   # + npm test once it exists
```
`<base>` is `dev`, or `feat/ui-redesign` in autopilot. Fix failures. Never skip, weaken or
delete a test to get green.

## 6. Push and open the PR
`git push -u origin <branch>`, then `gh pr create --base dev`. The PR body has:
1. Summary and a link to the spec.
2. **How to test on the preview**: numbered end-user clicks, adapted from the spec's section.
3. Whether the backend must be deployed first (any API or migration change: yes).
4. Checks run and their results.
5. **Questions for the developer**: anything you decided that was theirs to decide.
Then set the session's row in `docs/STATUS.md` to `🔍 PR open` and push that too.

## 7. Never
Merge a PR (sole exception: autopilot, §10) · push to `dev` or `main` · force-push a branch you didn't create · change CI or
deploy workflows unless the spec says so · add or print secrets · run Deploy to Azure.

## 8. Blocked or unsure
Spec contradicts the code, or a choice is the developer's: make the safest reasonable choice,
record it under "Questions for the developer", and open the PR as a **draft** if the choice is
risky. Don't stop with nothing pushed.

## 9. Review comments
When asked to address PR comments: fix on the same branch, push, and reply to each comment
saying what changed.

## 10. Autopilot — build every remaining session on the build branch
Used when the prompt says **autopilot**, normally from a scheduled run. The developer does not
review each session: the AI merges its own work into the build branch **`feat/ui-redesign`**,
and the developer tests the result there as an end user, at
`https://litprism-git-feat-ui-redesign-suttipongmungkala-2207.vercel.app`. `dev` (= the live
site) is untouched until the developer merges the final PR. This section overrides §3, §6 and
§7's "Merge a PR" for PRs into `feat/ui-redesign` only. **One session per run**; each run starts
with a fresh context. A merge into `feat/ui-redesign` starts the next run at once (GitHub
trigger); a schedule every 3 h is the fallback.

**1. Sync.** `git fetch origin && git checkout feat/ui-redesign && git pull`, then read
`docs/STATUS.md`. In scope: rows 17.2–18.6 (17.5 may become 17.5a/17.5b) and any `fix/…`, `feat/…` or `infra/…` rows below them (an `infra/…` spec may change CI and deploy
files as it says; running a deploy stays forbidden).
A `⏳` row comes before **Finish** even when the PR into `dev` is open: the fix lands on
`feat/ui-redesign` and that PR updates by itself.

**2. Pick the work** (first rule that matches):
- A row is `🚧` but its PR into `feat/ui-redesign` is already merged
  (`gh pr list --base feat/ui-redesign --head <branch> --state merged`) → the previous run just
  finished and hasn't updated the row yet. Set it to `✅ Built (PR #<n>)` (§3's push rules) and
  apply these rules again.
- A row is `🚧 Building (started <UTC time>)`, started **less than 5 h ago** → another run owns
  it. Stop, change nothing.
- A row is `🚧` and older than 5 h → that run died; take it over and continue its branch from
  origin if it exists.
- A row is `⚠️ Blocked` → stop, change nothing. Later sessions build on earlier ones; don't skip.
- Otherwise the **first** row in order that is `⏳`.
- No `⏳`/`🚧` rows left and all are `✅ Built` → go to **Finish**.

**3. Claim it.** Set the row to `🚧 Building (started <UTC now, e.g. 2026-12-28 14:05Z>)`,
commit only `docs/STATUS.md` (`docs: start Session X`) and push it **straight to
`feat/ui-redesign`** (status edits are the only direct pushes allowed there). If the push is
rejected because the branch moved, `git pull --rebase` and push again; if the row is then no
longer `⏳`, another run claimed it: stop.

**4. Build.** Branch `<branch from STATUS.md>` from `origin/feat/ui-redesign` and work the whole
spec (§1, §2, §4, §5; `<base>` = `feat/ui-redesign`). Read the merged PRs of earlier sessions
(`gh pr list --base feat/ui-redesign --state merged`) for decisions you must stay consistent with.

**5. Backend rules (18.x).** The backend is deployed only once, at the end, while the live site
still runs the old frontend for a short time. So: migrations only **add** (tables, nullable or
defaulted columns), and API changes stay backward compatible where the spec allows. Until then
the preview calls the *old* deployed backend, so 18.x screens may fail on the preview: say so in
the PR, don't work around it.

**6. PR and merge.** `gh pr create --base feat/ui-redesign`, body as in §6. Then
`gh pr checks <n> --watch`. On failure: fix, push, watch again, up to **3 rounds**.
- All green → `gh pr merge <n> --merge --delete-branch`; on `feat/ui-redesign` set the row to
  `✅ Built (PR #<n>)`, commit and push. Stop.
- Still red → `gh pr ready <n> --undo` (draft), set the row to
  `⚠️ Blocked (PR #<n>): <one line why>`, commit and push. Stop.

**Finish** (every row ✅ Built). If an open PR from `feat/ui-redesign` into `dev` exists, stop
(a fix spec may tell you to update its description first).
Otherwise open it: `gh pr create --base dev --head feat/ui-redesign`, title
`UI redesign + review features (Sessions 17.2–18.6)`. Body:
1. One line per session, linking its PR.
2. **Before you test: deploy the backend.** GitHub → Actions → Deploy to Azure → Run workflow →
   *Use workflow from* `feat/ui-redesign` → Run. Wait for green (it also runs the migrations).
3. **Test script**: one numbered end-user walk through the whole journey on the preview link
   (sign in → new review wizard → criteria → search/upload → calibrate → screen → spot-check →
   full text with reasons → PRISMA, methods text, exports, activity log), plus the phone layout.
4. Every "Questions for the developer" from the session PRs, collected and numbered.
5. **Then**: merge this PR (the live site updates within minutes). Do it soon after the deploy.

Never merge the PR into `dev`, and never run Deploy to Azure.
