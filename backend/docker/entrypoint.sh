#!/bin/sh
set -e

case "$1" in
  api)
    if [ "${MIGRATE_ON_START:-true}" = "true" ]; then
      alembic upgrade head
    fi
    exec uvicorn app.main:app --host 0.0.0.0 --port 8000 \
      --workers "${WEB_CONCURRENCY:-2}" --proxy-headers --forwarded-allow-ips="*" \
      --timeout-keep-alive 30 --no-access-log
    ;;
  worker)
    exec arq app.tasks.WorkerSettings
    ;;
  migrate)
    exec alembic upgrade head
    ;;
  *)
    exec "$@"
    ;;
esac
