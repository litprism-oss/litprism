# LitPrism — Infra: move the backend from Azure to one Linux server (Oracle Cloud first)

> Reference document for Claude Code. Do not modify.
> Covers: `apps/litprism-app/server/` (new), `.github/workflows/deploy-server.yml` (new),
> `apps/litprism-app/docker-entrypoint.sh`, `apps/litprism-app/DEPLOY.md`. **This spec allows CI /
> deploy changes**; it does not allow running any deploy.
> Branch: `infra/server` (from `feat/ui-redesign`; PR into `feat/ui-redesign`)

---

## Why

The Azure backend runs on an employer-provided credit that ends in early 2027. Decisions
(2026-12-27):
- **Primary host:** Oracle Cloud **Always Free**, one **Ampere A1** (Arm) instance with 2 OCPUs and
  12 GB RAM, Ubuntu 24.04 (aarch64), in the home region (Zurich or Frankfurt). The account is
  upgraded to Pay As You Go to avoid idle reclamation, with a budget alert.
- **Fallback host:** Hetzner Cloud (e.g. CPX02, x86) if Oracle reclaims the instance or closes the
  account.
- The same files must run on either host. Nothing Oracle-specific goes in `compose.yml`.
- Supabase (database) and Vercel (frontend) do not move. The API keeps the name `api.litprism.org`,
  so Vercel's `VITE_API_URL` / `VITE_WS_URL` do not change: only DNS does.

Do **not** delete or edit the Azure files (`apps/litprism-app/azure/`, `deploy-azure.yml`).

## Layout on the server

`/opt/litprism/` holds `compose.yml`, `Caddyfile` and `.env` (mode 600, written by each deploy).
Docker Compose runs four containers, all `restart: unless-stopped`. Memory limits come from env
with defaults sized for the Oracle instance. `.env` can lower them for a 1 GB host.

| Service | Image | Command / notes | `mem_limit` (env, default) |
|---|---|---|---|
| `caddy` | `caddy:2-alpine` | ports 80 and 443; reverse proxy to `api:8000` (WebSockets work as-is); automatic Let's Encrypt; volumes for `/data` and `/config` | `CADDY_MEM` 128m |
| `api` | backend image | `LITPRISM_ROLE=api`, one uvicorn process; no published port | `API_MEM` 1g |
| `worker` | backend image | `LITPRISM_ROLE=worker`, `CELERY_CONCURRENCY` (default 2) | `WORKER_MEM` 2g |
| `redis` | `redis:7-alpine` | `--save "" --appendonly no --maxmemory 128mb --maxmemory-policy noeviction` (a queue must never evict; screening is resumable) | `REDIS_MEM` 192m |

Caddyfile: one site block for `{$API_DOMAIN}` (default `api.litprism.org`), and a second one for
`{$TEST_DOMAIN}` when set, so the developer can test before DNS moves. Use
`<ip-with-dashes>.sslip.io`, which resolves to the server and gets a real certificate. Add
`encode gzip` and allow request bodies up to 50 MB (uploads).

Worker memory: add an optional `CELERY_MAX_MEMORY_PER_CHILD` (KiB) to `docker-entrypoint.sh`,
passed as `--max-memory-per-child`, unset by default (so Azure behaviour does not change). The
deploy sets it to `1500000`.

## Files to add

1. **`apps/litprism-app/server/cloud-init.yml`**, pasted into the provider's cloud-init / "user
   data" box at instance creation. It works on Oracle and Hetzner Ubuntu 24.04 images, and it:
   - creates user `deploy` in group `docker`, with no password. Its `ssh_authorized_keys` come from
     a `REPLACE_WITH_PUBLIC_KEY` placeholder that the developer fills in; document this at the top.
     Root login and password auth are off.
   - installs Docker Engine + compose plugin from Docker's apt repo (arm64 and amd64),
     `unattended-upgrades` (security updates, automatic reboot at 04:00 if needed) and `fail2ban`.
   - **Host firewall:** Oracle's Ubuntu images ship `iptables` rules in `/etc/iptables/rules.v4`
     that reject everything except SSH. Insert ACCEPT rules for TCP 80 and 443 before the REJECT
     rule and persist them with `netfilter-persistent save`. On images without those rules
     (Hetzner), use `ufw` to allow 22, 80 and 443. Detect which case applies; never run both.
   - makes a 2 GB swap file (`vm.swappiness=10`).
   - sets Docker's log driver to `local` with rotation (max 10 MB × 3).
   - creates `/opt/litprism` owned by `deploy`.
   It must be idempotent and contain **no secrets**.
2. **`apps/litprism-app/server/compose.yml`** and **`apps/litprism-app/server/Caddyfile`**, as above.
   The image comes from `${LITPRISM_IMAGE}`, and both app services read `/opt/litprism/.env`.
3. **`.github/workflows/deploy-server.yml`** ("Deploy to server", `workflow_dispatch` only,
   `concurrency: deploy-server`, permissions `contents: read`, `packages: write`). Jobs:
   1. **build** (matrix): `linux/arm64` on `ubuntu-24.04-arm` and `linux/amd64` on `ubuntu-latest`.
      Each builds `apps/litprism-app/Dockerfile` natively (no QEMU), pushes a per-arch tag to
      `ghcr.io/litprism-oss/litprism-backend`, and uses the Actions cache.
   2. **manifest:** `docker buildx imagetools create` a multi-arch tag `:<sha12>` from the two.
   3. **migrate:** check the DB URLs (reuse `apps/litprism-app/azure/check_db_urls.py`), then run
      `alembic upgrade head` exactly as `deploy-azure.yml` does (`DATABASE_URL_DIRECT`).
   4. **deploy:** SSH as `deploy@${{ secrets.SERVER_HOST }}` with `secrets.SERVER_SSH_KEY`. Pin the
      host key from `secrets.SERVER_KNOWN_HOSTS`, and fail if it is missing: no
      `StrictHostKeyChecking=no`.
      - Copy `compose.yml` and `Caddyfile`.
      - Write `.env` from the same secrets and variables `deploy-azure.yml` passes. Use the same
        LLM-provider fallback as `deploy.sh`, plus `CELERY_BROKER_URL` /
        `CELERY_RESULT_BACKEND=redis://redis:6379/0`, `API_DOMAIN`, optional `TEST_DOMAIN` (GitHub
        variable `SERVER_TEST_DOMAIN`), `CELERY_MAX_MEMORY_PER_CHILD`, and optional overrides from
        GitHub variables `SERVER_API_MEM`, `SERVER_WORKER_MEM`, `SERVER_CELERY_CONCURRENCY`.
      - Write `.env` through stdin with `umask 077`. Never echo it, and never put secrets on a
        command line.
      - `docker login ghcr.io` with the job's `GITHUB_TOKEN` via `--password-stdin`, then
        `docker compose pull && docker compose up -d --remove-orphans`, `docker logout ghcr.io`, and
        `docker image prune -af --filter "until=72h"`.
   5. **health:** poll `https://$TEST_DOMAIN/docs` if set, else `https://api.litprism.org/docs`, for up
      to 3 minutes. On failure print the last 50 lines of `docker compose logs api worker` (never
      `.env`).
   Same `AUTH_DISABLED` warning as `deploy.sh`.

## DEPLOY.md

Add a section at the top, **"Hosting: one Linux server (current: Oracle Cloud Always Free)"**, and
mark the Azure sections "legacy, being retired". It must cover:
- the table of services;
- **Oracle setup**, step by step:
  - sign up and choose the home region (Zurich or Frankfurt);
  - upgrade to Pay As You Go, and create a budget alert at 1 CHF;
  - create the instance: shape VM.Standard.A1.Flex with 2 OCPUs / 12 GB, Ubuntu 24.04, a public
    IPv4, your SSH key, and the cloud-init file;
  - add VCN security-list ingress rules for TCP 80 and 443 from 0.0.0.0/0;
  - what "Out of host capacity" means (retry later, or try another availability domain);
- **the Always Free limits and reclamation rule** (CPU, network and memory under 20 % for 7 days),
  why Pay As You Go is used, and a warning that only Always Free shapes and sizes stay free;
- **Hetzner fallback:** CPX02 or CX23, the same cloud-init, lowering memory through `SERVER_*`
  variables;
- the GitHub secrets: `SERVER_HOST`, `SERVER_SSH_KEY`, `SERVER_KNOWN_HOSTS`, plus the optional
  variables;
- logs (`ssh deploy@host 'cd /opt/litprism && docker compose logs -f api'`), restart, and rollback
  (redeploy an older commit);
- the DNS switch (an `A` record for `api` → the server IPv4, then drop the old Azure record);
- deleting Azure afterwards (`litprism-rg`, and the federated credentials).

## Tests / checks
- `docker compose -f apps/litprism-app/server/compose.yml config` validates (with a dummy env).
- `actionlint` (or `yamllint` if actionlint is unavailable) on the new workflow; `shellcheck` on
  `docker-entrypoint.sh` and any new scripts.
- The image builds for both `linux/amd64` and `linux/arm64`: check the Dockerfile has no arch-specific
  steps. Its `uv` copy and its Python wheels must exist for arm64; fix them if not.
- Backend `pytest` and frontend checks still pass.
- No secret values in any committed file; `grep -rn` for "PRIVATE KEY", "sk-", "password=".

## How to test (the developer, after merge — in the PR body)
1. **Oracle:**
   - sign up and pick Zurich or Frankfurt as the home region;
   - upgrade to Pay As You Go, and add a budget alert;
   - create the A1 instance (2 OCPUs / 12 GB, Ubuntu 24.04) with your SSH key, pasting
     `apps/litprism-app/server/cloud-init.yml` with your public key filled in;
   - open TCP 80 and 443 in the VCN security list.
2. Set GitHub secrets `SERVER_HOST`, `SERVER_SSH_KEY` and `SERVER_KNOWN_HOSTS`, and the variable
   `SERVER_TEST_DOMAIN=<ip-with-dashes>.sslip.io`.
3. Actions → **Deploy to server** → *Use workflow from* `feat/ui-redesign` → Run. Wait for green.
4. Open `https://<ip-with-dashes>.sslip.io/docs`: the API docs load.
5. Change DNS: `api.litprism.org` `A` → the server IPv4. After it propagates, open
   `https://api.litprism.org/docs`, then test the app on the preview.
6. When happy: merge PR #105, then delete `litprism-rg` in Azure.
