#!/usr/bin/env bash
# Server-side deploy script. Run on the Ubuntu VM as the cvapp user (e.g. via GitHub Actions SSH).
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/cv-intelligence}"
BRANCH="${BRANCH:-main}"

echo "[deploy] $(date -u +%FT%TZ) fetching origin/${BRANCH} in ${APP_DIR}"
cd "$APP_DIR"
git fetch --prune origin "$BRANCH"
git reset --hard "origin/${BRANCH}"

echo "[deploy] installing Python dependencies"
"$APP_DIR/.venv/bin/pip" install --quiet --upgrade pip
"$APP_DIR/.venv/bin/pip" install --quiet -r backend/requirements.txt

echo "[deploy] running migrations and collectstatic"
cd "$APP_DIR/backend"
"$APP_DIR/.venv/bin/python" manage.py migrate --noinput
"$APP_DIR/.venv/bin/python" manage.py collectstatic --noinput

echo "[deploy] building frontend"
cd "$APP_DIR/frontend"
npm ci --no-audit --no-fund
npm run build

echo "[deploy] restarting services"
sudo -n systemctl restart cv-backend
sudo -n systemctl restart cv-celery
sudo -n systemctl reload nginx

echo "[deploy] complete at $(date -u +%FT%TZ)"
