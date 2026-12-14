#!/bin/bash
# Backend on loopback only; Next.js on Cloud Run's $PORT.
#
# Next.js starts only after the backend answers /api/health: Cloud Run's
# startup probe watches $PORT, and CPU is only guaranteed until that probe
# passes, so a backend still importing when Next.js comes up would be
# starved of CPU and never finish starting.
#
# If either process exits, stop the container so Cloud Run replaces it
# instead of serving a half-working app.
python -m src.api &
for _ in $(seq 1 120); do
    if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)" 2>/dev/null; then
        break
    fi
    kill -0 $! 2>/dev/null || { echo "backend exited during startup" >&2; exit 1; }
    sleep 1
done
echo "backend ready, starting frontend"
cd /app/frontend
node node_modules/next/dist/bin/next start -H 0.0.0.0 -p "${PORT:-8080}" &
wait -n
exit 1
