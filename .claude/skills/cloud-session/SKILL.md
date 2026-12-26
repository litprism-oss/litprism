---
name: cloud-session
description: Rules for running a LitPrism build session unattended — in a Claude Code cloud session (claude.ai/code, remote or background agent) or whenever the prompt says "cloud-session mode", "autonomous", "while I'm away" or "open a PR when done". Covers setup, branching, working the whole spec without stopping, required checks, committing, pushing, opening the PR into dev with "How to test on the preview", and what never to do. Load it before the first edit of any unattended run, together with the implement skill.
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
cd apps/litprism-app/backend && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/ -q
cd apps/litprism-app/frontend && npm run build && npm run lint   # + npm test once it exists
```
Fix failures. Never skip, weaken or delete a test to get green.

## 6. Push and open the PR
`git push -u origin <branch>`, then `gh pr create --base dev`. The PR body has:
1. Summary and a link to the spec.
2. **How to test on the preview**: numbered end-user clicks, adapted from the spec's section.
3. Whether the backend must be deployed first (any API or migration change: yes).
4. Checks run and their results.
5. **Questions for the developer**: anything you decided that was theirs to decide.
Then set the session's row in `docs/STATUS.md` to `🔍 PR open` and push that too.

## 7. Never
Merge a PR · push to `dev` or `main` · force-push a branch you didn't create · change CI or
deploy workflows unless the spec says so · add or print secrets · run Deploy to Azure.

## 8. Blocked or unsure
Spec contradicts the code, or a choice is the developer's: make the safest reasonable choice,
record it under "Questions for the developer", and open the PR as a **draft** if the choice is
risky. Don't stop with nothing pushed.

## 9. Review comments
When asked to address PR comments: fix on the same branch, push, and reply to each comment
saying what changed.
