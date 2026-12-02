#!/usr/bin/env bash
# Runs on the server (called by the GitHub Actions deploy job). Starts Nextfit and health-checks it.
# Touches only this stack: its own folder, container, volume and port.
set -euo pipefail
ROOT="/opt/apps/tophub/production"
cd "$ROOT/src/deploy"

if ! docker info >/dev/null 2>&1; then docker() { sudo -n "$(command -v docker)" "$@"; }; fi

# The keys arrive from the LLM_GATEWAY_KEY, GEMINI_API_KEY and TOPHUB_GITHUB_TOKEN GitHub secrets. With no model key the
# cards use the projects' own words; with no GitHub token, GitHub is searched three times slower.
export PORT="${PORT:-8091}"
(umask 077 && {
  echo "PORT=$PORT"
  [ -z "${LLM_GATEWAY_KEY:-}" ] || echo "TOPHUB_LLM_KEY=$LLM_GATEWAY_KEY"
  [ -z "${GEMINI_API_KEY:-}" ] || echo "GEMINI_API_KEY=$GEMINI_API_KEY"
  [ -z "${TOPHUB_GITHUB_TOKEN:-}" ] || echo "TOPHUB_GITHUB_TOKEN=$TOPHUB_GITHUB_TOKEN"
  # briefings: email sender and the admin view (see compose.yml); all optional
  for k in RESEND_API_KEY EMAIL_FROM EMAIL_REPLY_TO GMAIL_USER GMAIL_APP_PASSWORD NEXTFIT_ADMIN_EMAILS NEXTFIT_ADMIN_TOTP_SECRET NEXTFIT_KEY_SECRET BENCHLM_API_KEY; do
    [ -z "${!k:-}" ] || echo "$k=${!k}"
  done
} > .env)
if [ -n "${RESEND_API_KEY:-}" ] && [ -n "${EMAIL_FROM:-}" ]; then echo "Briefings email through Resend."
elif [ -n "${GMAIL_USER:-}" ] && [ -n "${GMAIL_APP_PASSWORD:-}" ]; then echo "Briefings email through Gmail."
else echo "No email sender: sign-in is closed and due briefings are held in the outbox."; fi
if [ -n "${LLM_GATEWAY_KEY:-}" ]; then echo "Cards worded by the shared gateway."
elif [ -n "${GEMINI_API_KEY:-}" ]; then echo "Cards worded by Gemini."
else echo "No model key: the shelf words its cards from GitHub's descriptions."; fi

# Once, from the name Scout: stop the old stack (it holds the port) and copy its catalog into the new volume. The old
# volume and /opt/apps/scout stay as they were, as a backup, until removed by hand.
if docker volume inspect scout_data >/dev/null 2>&1 && ! docker volume inspect tophub_data >/dev/null 2>&1; then
  docker compose -p scout down --remove-orphans || true
  docker volume create --label com.docker.compose.project=tophub --label com.docker.compose.volume=data tophub_data >/dev/null
  docker run --rm -v scout_data:/from:ro -v tophub_data:/to python:3.13-alpine cp -a /from/. /to/
  echo "Moved the catalog from scout_data to tophub_data."
fi

docker network inspect ai-shared >/dev/null 2>&1 || docker network create ai-shared >/dev/null

docker compose pull -q
docker compose up -d --remove-orphans --force-recreate
docker image prune -f >/dev/null

for i in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
    curl -fsS "http://127.0.0.1:$PORT/health"; echo
    echo "Running on 127.0.0.1:$PORT (the office reads /tophub.json; the first fill takes about two minutes)"
    exit 0
  fi
  sleep 2
done
docker compose ps
docker compose logs --tail=80 tophub
exit 1
