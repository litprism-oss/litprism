# LitPrism — Feature: notifications when long tasks finish (in app and by email)

> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/backend/`, `frontend/`, `server/make-env.sh`, `deploy-server.yml`
> Prereq: `feat/screening-escalation` built on `feat/ui-redesign`.
> Branch: `feat/notifications` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Why

Decision from the developer (2026-12-30): screening and other long tasks can take minutes to
hours (and up to 24 h with `feat/batch-screening`). People should be able to leave and be told,
in the app and by email, when a task is done. The live progress status (progress bar, busy-AI
banner) stays exactly as it is; notifications are added on top.

## Events

One function `services/notifications.py: notify(db, *, user_ids, project_id, kind, title, body,
link, duration_seconds)` creates rows and sends email. Called when:

| kind | When | Title example |
|---|---|---|
| `screening_done` | a screening run reaches `completed` (after the automatic second pass) | "Abstract screening finished: Wilson disease review" |
| `screening_failed` | a run ends `failed` / `blocked` / with errors left | "Screening stopped: 12 records need a retry" |
| `fulltext_done` | full-text retrieval for a project finishes | "Full texts fetched: 48 of 60 found" |
| `benchmark_done` | a benchmark run completes or fails | "Benchmark finished: Wilson disease · Per-criterion" |
| `batch_done` | used by `feat/batch-screening` | — |

Body: one or two plain lines with the numbers (included / excluded / unsure / errors, time
taken). `link`: the app path to open (e.g. `/projects/<id>/screening`). Recipients: the project
owner and the user who started the task (deduplicated). Under `AUTH_DISABLED` that is the dev
user. Each event is sent once per run (guard with a unique key, e.g. `(kind, run_id)`).

## Data

- New table `notifications`: `id` (uuid str), `user_id` (FK users, cascade), `project_id`
  (nullable FK, cascade), `kind`, `title`, `body`, `link`, `dedupe_key` (unique with user_id),
  `created_at`, `read_at` (nullable), `emailed_at` (nullable).
- `users` gains `notify_email` (str, nullable: falls back to `users.email`) and
  `email_notifications` (str, default `long`): `long` = only tasks that took over 5 minutes, and
  every batch task; `all`; `off`.
- Migration: one new revision after the single head; only adds.

## Email

- Provider: **Resend** HTTP API (`POST https://api.resend.com/emails`) via `httpx`, no SDK. Env
  `RESEND_API_KEY` (secret) and `EMAIL_FROM` (variable, e.g. `LitPrism <notify@litprism.org>`).
- Not configured → no email is attempted, the in-app notification still appears, and Settings
  says "Email isn't set up on this server yet."
- Sent from a Celery task (`tasks.notifications.send_email`, 3 retries with backoff) so a slow
  provider never blocks screening. Plain text plus a simple HTML version: title, body, a button
  "Open in LitPrism" (`APP_URL` env + link; default `https://www.litprism.org`), and a footer
  "You get this because you started this task. Change it in Settings → Notifications."
- `make-env.sh` and `deploy-server.yml`: pass `RESEND_API_KEY` (secret), `EMAIL_FROM` and
  `APP_URL` (variables). Document them in `apps/litprism-app/DEPLOY.md`.
- Tests mock the HTTP call (no network).

## API

- `GET /notifications?unread=true|false` → newest first, max 50, plus `unread_count`.
- `POST /notifications/{id}/read`, `POST /notifications/read-all`.
- `GET /me/notification-settings`, `PUT /me/notification-settings` (`notify_email`,
  `email_notifications`), and `POST /me/notification-settings/test` (sends a test email; 409 with
  a plain message if email isn't set up).
- A user only ever sees their own notifications (404 otherwise). Add the routes to the auth test
  in `tests/test_auth.py`.

## Frontend

- **Bell** in the top bar (components/layout) with an unread badge; opens a popover with the
  latest notifications (title, body, time ago, a dot for unread); clicking one marks it read and
  navigates to its link; "Mark all as read". Empty state: "Nothing yet. We'll tell you here when
  a long task finishes."
- `useNotifications` hook: polls every 30 s, and invalidates when a project WebSocket sends a
  completion event. When a new one arrives while the app is open, show a toast (sonner, if the
  project already uses it; otherwise the existing toast component).
- Unread count in the browser tab title: "(2) LitPrism".
- **Settings → Notifications** (a dialog from the user menu, or the existing settings page if one
  exists): email address, "Email me: when long tasks finish (over 5 min) / for every task /
  never", "Send a test email". Plain words.
- Next to a running task's progress (screening, full text, benchmark) add one line: "You can
  leave this page. We'll notify you when it's done." Keep every existing loading status.

## Out of scope

- Browser push notifications, Slack, digest emails.
- Batch screening itself (`feat/batch-screening`).

## Tests

Backend: notify on run completion (once, even if the coordinator runs twice), recipients,
email threshold (`long` skips a 2-minute run, sends a 6-minute one), Resend payload with mocked
httpx, settings routes, read/read-all, ownership. Frontend build, lint, Vitest (badge count,
mark read).

## How to test on the preview

1. Settings → Notifications: enter your email, choose "for every task", Send a test email (works
   only after the developer set up Resend, see the PR).
2. Run a benchmark. When it finishes, the bell shows 1; the notification opens the Benchmarks page.
3. Check your inbox for the same message.

## Developer setup (in the PR description)

1. Create a free account at resend.com, add the domain `litprism.org`, and add the DNS records it
   shows in Cloudflare (DNS only). Wait for "Verified".
2. Create an API key (sending access). GitHub → Settings → Secrets → `RESEND_API_KEY`.
3. GitHub → Variables: `EMAIL_FROM` = `LitPrism <notify@litprism.org>`, `APP_URL` =
   `https://www.litprism.org` (or the preview URL while testing).
4. Run "Deploy to server".
