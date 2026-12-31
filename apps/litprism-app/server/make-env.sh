#!/usr/bin/env bash
# Prints the server's .env on stdout. Reads every value from the environment (the deploy job
# sets them from GitHub secrets and variables). Never run it with `set -x`, and send its output
# straight into `ssh ... 'umask 077; cat > .env'`: it must not reach a log or a command line.
set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL (Supabase transaction pooler string) is required}"
: "${SECRET_KEY:?SECRET_KEY is required}"
if [[ "${AUTH_DISABLED:-}" != "true" ]]; then
  : "${SUPABASE_URL:?SUPABASE_URL is required (the API refuses to start without it). Set it as a GitHub variable, or set AUTH_DISABLED=true for an open demo.}"
fi

# Values are written single-quoted so Compose reads them literally ($, #, spaces).
emit() {  # emit NAME VALUE  (skipped when VALUE is empty)
  local name="$1" value="${2:-}"
  [[ -n "$value" ]] || return 0
  if [[ "$value" == *"'"* || "$value" == *$'\n'* ]]; then
    echo "$name contains a quote or a newline, which a .env file cannot hold safely" >&2
    exit 2
  fi
  printf "%s='%s'\n" "$name" "$value"
}

# Provider: explicit LLM_PROVIDER wins; otherwise infer from whichever key is set (as deploy.sh).
provider="${LLM_PROVIDER:-}"
if [[ -z "$provider" ]]; then
  if [[ -n "${OPENAI_API_KEY:-}" ]]; then provider=openai
  elif [[ -n "${GEMINI_API_KEY:-}" ]]; then provider=gemini
  else provider=openai; fi
fi

if [[ "${AUTH_DISABLED:-}" == "true" ]]; then
  echo "WARNING: deploying with AUTH_DISABLED=true: the API is open to anyone with the link." >&2
fi

emit DATABASE_URL "$DATABASE_URL"
emit SECRET_KEY "$SECRET_KEY"
emit LLM_PROVIDER "$provider"
emit CORS_ORIGINS "${CORS_ORIGINS:-*}"
emit CELERY_BROKER_URL "redis://redis:6379/0"
emit CELERY_RESULT_BACKEND "redis://redis:6379/0"
emit LLM_MODEL "${LLM_MODEL:-}"
emit LLM_ESCALATION_MODEL "${LLM_ESCALATION_MODEL:-}"
emit SUPABASE_URL "${SUPABASE_URL:-}"
[[ "${AUTH_DISABLED:-}" == "true" ]] && emit AUTH_DISABLED true
emit ADMIN_EMAILS "${ADMIN_EMAILS:-}"
emit CORS_ORIGIN_REGEX "${CORS_ORIGIN_REGEX:-}"
emit BOOTSTRAP_OWNER_EMAIL "${BOOTSTRAP_OWNER_EMAIL:-}"
emit LLM_CONCURRENCY "${LLM_CONCURRENCY:-}"
emit LLM_DAILY_LIMIT "${LLM_DAILY_LIMIT:-}"
emit LLM_RPM "${LLM_RPM:-}"
emit LLM_RPM_LIMITS "${LLM_RPM_LIMITS:-}"
emit LLM_TIMEOUT "${LLM_TIMEOUT:-}"
emit LLM_TIMEOUT_LIMITS "${LLM_TIMEOUT_LIMITS:-}"
emit OPENAI_API_KEY "${OPENAI_API_KEY:-}"
emit GEMINI_API_KEY "${GEMINI_API_KEY:-}"
emit PUBMED_API_KEY "${PUBMED_API_KEY:-}"
emit SEMANTIC_SCHOLAR_API_KEY "${SEMANTIC_SCHOLAR_API_KEY:-}"
emit UNPAYWALL_EMAIL "${UNPAYWALL_EMAIL:-}"
emit SUPABASE_JWT_SECRET "${SUPABASE_JWT_SECRET:-}"
emit RESEND_API_KEY "${RESEND_API_KEY:-}"
emit EMAIL_FROM "${EMAIL_FROM:-}"
emit APP_URL "${APP_URL:-}"

# Read by compose.yml itself and by the entrypoint.
emit LITPRISM_IMAGE "${LITPRISM_IMAGE:?LITPRISM_IMAGE is required}"
emit API_DOMAIN "${API_DOMAIN:-api.litprism.org}"
emit TEST_DOMAIN "${TEST_DOMAIN:-}"
emit CELERY_MAX_MEMORY_PER_CHILD "${CELERY_MAX_MEMORY_PER_CHILD:-1500000}"
emit CELERY_CONCURRENCY "${CELERY_CONCURRENCY:-}"
emit API_MEM "${API_MEM:-}"
emit WORKER_MEM "${WORKER_MEM:-}"
