# Deploying LitPrism

| Piece | Where | Notes |
|---|---|---|
| React frontend | Vercel | Static Vite build |
| Postgres | Supabase | Managed database |
| API + Celery worker + Redis | Azure Container Apps | Deployed by `.github/workflows/deploy-azure.yml` |

The backend is one Docker image (`apps/litprism-app/Dockerfile`) run in two roles via
`LITPRISM_ROLE`: `api` (FastAPI) and `worker` (Celery with the beat scheduler embedded).
Both are pinned to exactly one replica: WebSocket progress state lives in the API process,
and a second worker would run the beat schedule twice. Redis runs as a small container in
the same Container Apps environment (internal only, no persistence).

Everything is in one resource group, `litprism-rg`, in `westeurope`.

## 1. Supabase (database)

1. Create a project and save the database password.
2. **Connect** shows several connection strings. Copy two:
   - **Transaction pooler** (port 6543) for the running app → secret `DATABASE_URL_POOLER`
   - **Session pooler** (port 5432 on the pooler host) for migrations → secret `DATABASE_URL_DIRECT`

   Use the *session pooler*, not the "direct connection": the direct host is IPv6-only and
   GitHub runners are IPv4.
3. Plain `postgresql://` strings work as-is; the app rewrites them to `postgresql+asyncpg://`.
   If the password contains `@ # / ?` characters, reset it to letters and numbers.

## 2. Azure (one-time, in Cloud Shell)

GitHub logs in to Azure with OIDC through a user-assigned managed identity, so there is no
password to store and no Entra app registration is needed (many tenants block those).

Open Azure Cloud Shell (Bash) from the portal, then:

```bash
az group create -n litprism-rg -l westeurope
for p in Microsoft.App Microsoft.OperationalInsights Microsoft.ContainerRegistry; do
  az provider register -n "$p"
done

SUB=$(az account show --query id -o tsv)
TENANT=$(az account show --query tenantId -o tsv)
az identity create -n litprism-deploy -g litprism-rg -l westeurope
CLIENT=$(az identity show -n litprism-deploy -g litprism-rg --query clientId -o tsv)
PRINC=$(az identity show -n litprism-deploy -g litprism-rg --query principalId -o tsv)

az role assignment create --assignee-object-id "$PRINC" --assignee-principal-type ServicePrincipal \
  --role Contributor --scope "/subscriptions/$SUB/resourceGroups/litprism-rg"

az identity federated-credential create --name github-dev \
  --identity-name litprism-deploy -g litprism-rg \
  --issuer https://token.actions.githubusercontent.com \
  --subject repo:litprism-oss/litprism:ref:refs/heads/dev \
  --audiences api://AzureADTokenExchange

echo "AZURE_CLIENT_ID=$CLIENT"
echo "AZURE_TENANT_ID=$TENANT"
echo "AZURE_SUBSCRIPTION_ID=$SUB"
```

The three printed IDs go into GitHub secrets (step 3). They are identifiers, not passwords.
The federated credential only trusts workflow runs on the `dev` branch of this repository.

Provider registration takes a few minutes. `az provider show -n Microsoft.App --query registrationState`
should say `Registered` before you run the workflow.

The identity is scoped to `litprism-rg` only. Check that the subscription's spending limit is
on (Cost Management) so the monthly credit can't turn into a card charge.

## 3. GitHub secrets and variables

Repo → **Settings → Secrets and variables → Actions**.

Secrets:

| Name | Value |
|---|---|
| `AZURE_CLIENT_ID` | printed in step 2 |
| `AZURE_TENANT_ID` | printed in step 2 |
| `AZURE_SUBSCRIPTION_ID` | printed in step 2 |
| `DATABASE_URL_POOLER` | Supabase transaction pooler string (6543) |
| `DATABASE_URL_DIRECT` | Supabase session pooler string (5432) |
| `SECRET_KEY` | any random string, 40+ characters |
| `OPENAI_API_KEY` **or** `GEMINI_API_KEY` | key for the LLM that screens abstracts (set one; Google AI Studio keys work for Gemini) |

Optional secrets: `PUBMED_API_KEY`, `SEMANTIC_SCHOLAR_API_KEY`, `UNPAYWALL_EMAIL`.

Variables (Variables tab, not Secrets):

| Name | Required | Value |
|---|---|---|
| `SUPABASE_URL` | **yes** | `https://<project-ref>.supabase.co` (Project Settings → API). The API refuses to start without it, and the deploy stops with an error if it is missing |
| `BOOTSTRAP_OWNER_EMAIL` | first deploy | your Google/GitHub email. The first time you sign in with it, you take ownership of the projects that existed before login was added |
| `ADMIN_EMAILS` | optional | comma-separated emails with unlimited credits (used from Session 16.3) |
| `CORS_ORIGINS` | optional | default `*` |
| `CORS_ORIGIN_REGEX` | optional | extra origins as a regex, for Vercel previews: `https://litprism-[a-z0-9-]+\.vercel\.app` (see "Preview deployments") |
| `LLM_PROVIDER` | optional | `openai`, `gemini`, `azure` or `ollama`. Inferred from whichever API key you set |
| `LLM_CONCURRENCY` | optional | articles screened at once; default 3 for Gemini (free keys rate-limit quickly), 10 for other providers |
| `LLM_MODEL` | optional | defaults: `gpt-4o-mini` for OpenAI, `gemini-3.5-flash-lite` for Gemini |

Optional secret `SUPABASE_JWT_SECRET`: only for an older Supabase project that still signs
tokens with a shared secret (Project Settings → API → JWT Secret). Leave it unset on a
current project: the API then verifies tokens with Supabase's public signing keys.

## Login

Every API route needs a Supabase access token (`Authorization: Bearer …`), and every project
belongs to one user. Other people's projects answer 404. Guests (anonymous Supabase sessions)
can create projects, upload, search and export but not run screening or full-text retrieval.

**Do not deploy the backend publicly until the login UI (Session 16.2) is merged**: the current
frontend sends no token, so every request would be rejected.

For local development set `AUTH_DISABLED=true` in `.env` (see `.env.example`). Every request is
then the fixed dev user, who also adopts projects that predate login. Never set it in
production. The API logs a warning at startup when it is on.

**Open demo without login.** Set the GitHub variable `AUTH_DISABLED` = `true` instead of
`SUPABASE_URL`, and leave the `VITE_SUPABASE_*` Vercel variables unset. Everyone with the link
then shares one account and can see and delete every project. Fine for a free-key demo with
disposable data; remove the variable and set up login before real use.

## 4. Deploy the backend

**Actions → Deploy to Azure → Run workflow** (branch `dev`). It provisions the registry,
environment and Redis, builds and pushes the image, runs `alembic upgrade head`, and
creates or updates the API and worker. Re-running it is safe and is how you redeploy.

The first step checks that both database secrets are reachable from a GitHub runner, and the run summary says which one is wrong (a Supabase *direct* host `db.<ref>.supabase.co` is IPv6-only and always fails). It prints no host names or passwords.

The run summary prints the API URL. Open `<url>/docs` to check it is up.

If the workflow misbehaves you can run the same script in Cloud Shell:
`bash apps/litprism-app/azure/deploy.sh infra`, push an image to the registry, then set
`IMAGE`, `DATABASE_URL`, `SECRET_KEY` and run `bash apps/litprism-app/azure/deploy.sh apps`.

## Operating the deployed apps

**Actions → Azure ops → Run workflow** (branch `dev`) works without a local `az` login:

| Action | What it does |
|---|---|
| `status` | provisioning state, revisions, replica counts, and the *names* (never values) of the env vars set |
| `logs` | the last N console log lines of `litprism-api` or `litprism-worker` |
| `restart` | restarts the latest revision, which drops stale database connections |
| `domain-info` / `domain-bind` / `domain-status` | the DNS records a custom domain needs; attach a name under `litprism.org` to the API with a managed certificate; list what is bound |

Log output goes through `azure/redact.py` first, because the Actions logs of a public repository
are public: database and Redis URLs, host names, API keys, bearer tokens and long secrets are
removed. It is a safety net, so still don't log secrets.

## Custom domain (litprism.org on Cloudflare)

Production names: the website at `litprism.org` (and `www`), the API at `api.litprism.org`.
Do the steps in this order: the site keeps working on the old addresses until the last step.

1. **Website.** Vercel → Settings → Domains → add `litprism.org` and `www.litprism.org` (make one
   redirect to the other). Vercel lists the DNS records it wants; add exactly those in Cloudflare
   (DNS → Records). Set each to **DNS only** (grey cloud).
2. **API: DNS.** Run **Azure ops** with `domain-info`. It prints two values:
   - a `CNAME` record: name `api`, target = the app's own address;
   - a `TXT` record: name `asuid.api`, value = the verification id.

   Add both in Cloudflare, **DNS only** (grey cloud), because Azure checks them directly when it
   issues the certificate.
3. **API: bind.** Run **Azure ops** with `domain-bind` and hostname `api.litprism.org`. It attaches
   the name and requests a free managed certificate (a minute or two). Check
   `https://api.litprism.org/docs`, and `domain-status` to see the binding.
4. **Point the site at the new API.** In Vercel set `VITE_API_URL=https://api.litprism.org` and
   `VITE_WS_URL=wss://api.litprism.org`, then Redeploy (they are baked in at build time).
5. **Allow the new site in CORS.** GitHub variable `CORS_ORIGINS` =
   `https://litprism.org,https://www.litprism.org` (add the `*.vercel.app` address while testing),
   then re-run **Deploy to Azure**.

Set the GitHub variable `API_CUSTOM_DOMAIN=api.litprism.org` as well. After every deploy the script
then checks the API still has that name bound and, if not, binds it again. (A deploy that hits an
Azure hiccup can otherwise leave the app without its custom domain; the symptom is the connection
being reset during the TLS handshake while the old `*.azurecontainerapps.io` address keeps working.)
The deploy also retries Azure calls that fail transiently, and decides whether an app exists from the
list of apps, never from the error text of `show`.

Cloudflare notes: leave records on DNS only unless you know you need the proxy. If you turn the
proxy on later, set SSL/TLS mode to **Full (strict)** or the browser gets redirect loops.

Supabase's Site URL and redirect URLs (Session 16.2) should use `https://litprism.org`.

## 5. Vercel (frontend)

1. Import the repo, set **Root Directory** to `apps/litprism-app/frontend` and
   **Production Branch** to `dev`.
2. Environment variables (Production and Preview):
   - `VITE_API_URL` = `https://<api-fqdn>`
   - `VITE_WS_URL` = `wss://<api-fqdn>`
   - `VITE_SUPABASE_URL` = your Supabase project URL, and `VITE_SUPABASE_ANON_KEY` = the
     `anon` public key (Supabase → Project Settings → API). With these set the site shows a
     login screen; the API requires a valid login, so set them **before** deploying the API.
     In Supabase → Authentication → URL Configuration, set the Site URL to your site and add
     it (plus `https://litprism.vercel.app`) to the redirect URLs.
3. Deploy. The `VITE_*` values are baked in at build time: redeploy after changing them.
4. Set the GitHub variable `CORS_ORIGINS` to your Vercel URL (e.g. `https://litprism.vercel.app`)
   and re-run the workflow.

## Preview deployments (test a PR in the browser)

Every pull request gets its own Vercel preview site, so a change can be tried as an end user
before it is merged. Cloud Claude Code sessions rely on this: they open a PR, and you test the
preview link from the PR page.

One-time setup:

1. **Vercel → Project → Settings → Git:** previews are on by default for every branch. Check
   that "Preview Deployments" is not disabled, and that the Vercel GitHub app comments the
   preview URL on PRs.
2. **Vercel → Settings → Environment Variables → Preview:** set `VITE_API_URL`, `VITE_WS_URL`,
   `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`. For frontend-only PRs these can point at the
   production API.
3. **GitHub variable `CORS_ORIGIN_REGEX`** = `https://litprism-[a-z0-9-]+\.vercel\.app`, then
   re-run **Deploy to Azure** once. (Adjust `litprism` if the Vercel project has another name;
   preview hosts look like `<project>-git-<branch>-<team>.vercel.app`.) `CORS_ORIGINS` stays the
   exact production list.
4. **Supabase → Authentication → URL Configuration → Redirect URLs:** add
   `https://litprism-*.vercel.app/**` so Google/GitHub sign-in returns to the preview.

Limits:

- **Production branch is `dev`.** Merging a PR into `dev` deploys the frontend to the real site
  straight away. Test on the preview first.
- **Backend changes are not previewed.** A preview frontend talks to the production API. For a
  PR that changes the API or database (Sessions 18.x), either deploy the backend (Deploy to
  Azure) right after merging and test on the real site, or set up a staging API (a second
  Container App + Supabase branch) and point the Preview `VITE_API_URL` at it.

## Cost and shutting down

Three always-on containers (about 1.25 vCPU / 2.5 GiB in total) plus a Basic container
registry. Watch **Cost Management → Cost analysis** after the first days. To stop all charges:

```bash
az group delete -n litprism-rg --yes --no-wait
```

The Supabase database and Vercel site are unaffected. Moving to another host later means
re-using the same Dockerfile: set `LITPRISM_ROLE=api` and `LITPRISM_ROLE=worker` on two
services, plus a Redis instance and the same environment variables.
