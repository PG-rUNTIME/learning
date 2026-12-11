#!/usr/bin/env bash
# One command to run the whole platform: database, cache, API, worker, web app and data loading.
# Usage:  ./start.sh        Then open http://localhost:3000
set -euo pipefail
cd "$(dirname "$0")"

command -v docker >/dev/null 2>&1 || { echo "Docker isn't installed. Get Docker Desktop: https://www.docker.com/products/docker-desktop/"; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker isn't running. Open Docker Desktop, wait until it says 'running', then run ./start.sh again."; exit 1; }

if [ ! -f .env ]; then
  echo "Creating .env with fresh secrets..."
  cp .env.example .env
  rand() { openssl rand -hex 32; }
  for key in JWT_SECRET ADMIN_API_KEY WEB_PROXY_SECRET; do
    sed -i.bak "s|^${key}=.*|${key}=$(rand)|" .env
  done
  sed -i.bak "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand)|" .env && rm -f .env.bak
  echo "Add an AI key (GEMINI_API_KEY, OPENAI_API_KEY, ...) to .env for the tutor, then run ./start.sh again."
fi

echo "Building and starting (the first time takes a few minutes)..."
docker compose up -d --build api web worker
echo "Loading questions, lessons and road signs..."
docker compose run --rm seed

echo
echo "Ready:  http://localhost:3000   (choose 'Create account')"
echo "API docs:                        http://localhost:8001/docs"
echo "Make yourself admin afterwards:  docker compose exec api llb make-admin you@example.com"
echo "Stop everything:                 docker compose down"
