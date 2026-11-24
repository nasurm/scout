#!/usr/bin/env bash
# Runs on the server (called by the GitHub Actions deploy job). Starts the scout and health-checks it.
# Touches only this stack: its own folder, container, volume and port.
set -euo pipefail
ROOT="/opt/apps/scout/production"
cd "$ROOT/src/deploy"

if ! docker info >/dev/null 2>&1; then docker() { sudo -n "$(command -v docker)" "$@"; }; fi

# The keys arrive from the LLM_GATEWAY_KEY, GEMINI_API_KEY and SCOUT_GITHUB_TOKEN GitHub secrets. With no model key the
# cards use the projects' own words; with no GitHub token, GitHub is searched three times slower.
export PORT="${PORT:-8091}"
(umask 077 && {
  echo "PORT=$PORT"
  [ -z "${LLM_GATEWAY_KEY:-}" ] || echo "SCOUT_LLM_KEY=$LLM_GATEWAY_KEY"
  [ -z "${GEMINI_API_KEY:-}" ] || echo "GEMINI_API_KEY=$GEMINI_API_KEY"
  [ -z "${SCOUT_GITHUB_TOKEN:-}" ] || echo "SCOUT_GITHUB_TOKEN=$SCOUT_GITHUB_TOKEN"
} > .env)
if [ -n "${LLM_GATEWAY_KEY:-}" ]; then echo "Cards worded by the shared gateway."
elif [ -n "${GEMINI_API_KEY:-}" ]; then echo "Cards worded by Gemini."
else echo "No model key: the shelf words its cards from GitHub's descriptions."; fi

docker network inspect ai-shared >/dev/null 2>&1 || docker network create ai-shared >/dev/null

docker compose pull -q
docker compose up -d --remove-orphans --force-recreate
docker image prune -f >/dev/null

for i in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
    curl -fsS "http://127.0.0.1:$PORT/health"; echo
    echo "Running on 127.0.0.1:$PORT (the office reads /scout.json; the first fill takes about two minutes)"
    exit 0
  fi
  sleep 2
done
docker compose ps
docker compose logs --tail=80 scout
exit 1
