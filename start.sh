#!/usr/bin/env bash
# Starts the whole platform on this computer: database, API, worker and web app.
# Usage:  cd ~/Downloads/VID && ./start.sh        Then open http://localhost:3000
set -euo pipefail
cd "$(dirname "$0")/backend"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker isn't installed. Install Docker Desktop from https://www.docker.com/products/docker-desktop/ , open it, then run ./start.sh again."
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Docker Desktop isn't running. Open it, wait until it says 'running', then run ./start.sh again."
  exit 1
fi
if [ ! -f .env ]; then
  echo "backend/.env is missing. Copy backend/.env.example to backend/.env and fill it in."
  exit 1
fi

echo "Building and starting (the first time takes a few minutes)..."
docker compose up -d --build

echo "Waiting for the API..."
for _ in $(seq 1 60); do
  if docker compose exec -T api python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/healthz')" >/dev/null 2>&1; then break; fi
  sleep 3
done

if [ ! -f .first-run-done ]; then
  echo "Loading the questions (first run only)..."
  docker compose exec -T api llb import-questions /data/extracted/questions.json
  touch .first-run-done
fi

# Re-index the highway code for the tutor whenever the text changes.
HC_HASH=$(shasum ../extracted/highway_code.md | cut -d' ' -f1)
if [ "$(cat .highway-code-hash 2>/dev/null)" != "$HC_HASH" ]; then
  echo "Indexing the highway code for the AI tutor..."
  docker compose exec -T api llb ingest-highway-code /data/extracted/highway_code.md --source "Highway Code"
  echo "$HC_HASH" > .highway-code-hash
fi

echo "Loading the course: lessons, voiceovers, road signs and explanations..."
docker compose exec -T api llb import-course --signs /data/extracted/signs

echo
echo "Ready:  http://localhost:3000   (choose 'Create account')"
echo "Make yourself admin afterwards:  cd backend && docker compose exec api llb make-admin you@example.com"
echo "Stop everything:                 cd backend && docker compose down"
