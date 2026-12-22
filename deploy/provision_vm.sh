#!/usr/bin/env bash
# One-time provisioning script for a fresh Ubuntu 22.04/24.04 VM.
# Usage:
#   sudo DOMAIN=cv.example.com bash deploy/provision_vm.sh
#   (optional) REPO_URL=... BRANCH=main
#
# This installs system packages, clones the app, builds the frontend and installs
# systemd/Nginx unit files. It does NOT write secrets: create
# /opt/cv-intelligence/backend/.env from deploy/env.production.example afterwards.
set -euo pipefail

DOMAIN="${DOMAIN:-cv.example.com}"
REPO_URL="${REPO_URL:-https://github.com/aunikml/cvsorter.git}"
BRANCH="${BRANCH:-main}"
APP_DIR="/opt/cv-intelligence"
APP_USER="cvapp"
DATA_DIR="/var/lib/cv-intelligence"
MEDIA_DIR="${DATA_DIR}/media"
ETC_DIR="/etc/cv-intelligence"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run with sudo: sudo DOMAIN=${DOMAIN} bash $0" >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive

echo "[provision] installing base packages"
apt-get update
apt-get install -y --no-install-recommends \
  git curl ca-certificates sudo build-essential libpq-dev \
  python3 python3-venv python3-dev python3-pip \
  postgresql postgresql-contrib \
  redis-server nginx tesseract-ocr certbot python3-certbot-nginx

echo "[provision] installing Node.js 22"
if ! command -v node >/dev/null 2>&1 || [[ "$(node -v | sed 's/^v//' | cut -d. -f1)" -lt 20 ]]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
  apt-get install -y nodejs
fi

echo "[provision] installing pgvector extension"
PG_MAJOR="$(pg_lsclusters -h | awk 'NR==1 {print $1}')"
if [[ -z "${PG_MAJOR}" ]]; then
  echo "Unable to detect PostgreSQL version" >&2
  exit 1
fi
if ! apt-get install -y "postgresql-${PG_MAJOR}-pgvector"; then
  echo "[provision] package postgresql-${PG_MAJOR}-pgvector unavailable; building pgvector from source"
  apt-get install -y "postgresql-server-dev-${PG_MAJOR}"
  TMPDIR_PGV="$(mktemp -d)"
  git clone --branch v0.8.0 --depth 1 https://github.com/pgvector/pgvector.git "${TMPDIR_PGV}/pgvector"
  make -C "${TMPDIR_PGV}/pgvector"
  make -C "${TMPDIR_PGV}/pgvector" install
  rm -rf "${TMPDIR_PGV}"
fi

echo "[provision] creating service user and directories"
if ! id -u "${APP_USER}" >/dev/null 2>&1; then
  useradd --system --create-home --shell /bin/bash "${APP_USER}"
fi
install -d -o "${APP_USER}" -g "${APP_USER}" "${APP_DIR}"
install -d -o "${APP_USER}" -g "${APP_USER}" "${DATA_DIR}" "${MEDIA_DIR}"
install -d -o root -g "${APP_USER}" -m 750 "${ETC_DIR}"

if [[ ! -d "${APP_DIR}/.git" ]]; then
  echo "[provision] cloning ${REPO_URL}"
  sudo -u "${APP_USER}" git clone --branch "${BRANCH}" "${REPO_URL}" "${APP_DIR}"
else
  echo "[provision] repository already present at ${APP_DIR}; skipping clone"
fi
chown -R "${APP_USER}:${APP_USER}" "${APP_DIR}"
install -d -o "${APP_USER}" -g "${APP_USER}" "${APP_DIR}/backend/logs" "${APP_DIR}/backend/media"

echo "[provision] installing Python dependencies and building frontend"
sudo -u "${APP_USER}" python3 -m venv "${APP_DIR}/.venv"
sudo -u "${APP_USER}" "${APP_DIR}/.venv/bin/pip" install --quiet --upgrade pip
sudo -u "${APP_USER}" "${APP_DIR}/.venv/bin/pip" install --quiet -r "${APP_DIR}/backend/requirements.txt"
sudo -u "${APP_USER}" bash -c "cd '${APP_DIR}/frontend' && npm ci --no-audit --no-fund && npm run build"

echo "[provision] installing systemd units and sudoers rule"
install -m 644 "${APP_DIR}/deploy/systemd/cv-backend.service" /etc/systemd/system/cv-backend.service
install -m 644 "${APP_DIR}/deploy/systemd/cv-celery.service" /etc/systemd/system/cv-celery.service
cat > /etc/sudoers.d/cv-intelligence-deploy <<EOF
${APP_USER} ALL=(root) NOPASSWD: /usr/bin/systemctl restart cv-backend, /usr/bin/systemctl restart cv-celery, /usr/bin/systemctl reload nginx, /usr/bin/systemctl start cv-backend, /usr/bin/systemctl start cv-celery
EOF
chmod 440 /etc/sudoers.d/cv-intelligence-deploy
visudo -cf /etc/sudoers.d/cv-intelligence-deploy >/dev/null
systemctl daemon-reload
systemctl enable postgresql redis-server nginx
systemctl enable --now postgresql redis-server nginx
systemctl enable cv-backend cv-celery

echo "[provision] installing Nginx site for ${DOMAIN}"
sed "s/__DOMAIN__/${DOMAIN}/g" "${APP_DIR}/deploy/nginx/cv-intelligence.conf" > /etc/nginx/sites-available/cv-intelligence
ln -sf /etc/nginx/sites-available/cv-intelligence /etc/nginx/sites-enabled/cv-intelligence
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable nginx
systemctl reload nginx || systemctl start nginx

cat <<EOF

[provision] Provisioning complete. Next steps:

  1. Create PostgreSQL role/database and pgvector extension (one command):
       sudo DB_PASSWORD='<db-password>' bash ${APP_DIR}/deploy/setup_postgres.sh

  2. Create the environment file:
       sudo -u ${APP_USER} cp ${APP_DIR}/deploy/env.production.example ${APP_DIR}/backend/.env
       sudo chmod 600 ${APP_DIR}/backend/.env
       # edit ${APP_DIR}/backend/.env (domain, secret key, DB password, Gemini key)
       # Keep DB_PASSWORD identical to the password used in step 1.
       # copy Google service-account JSON to ${ETC_DIR}/google-drive-sa.json (chmod 640, root:${APP_USER})

  3. Initialise the database and static files:
       cd ${APP_DIR}/backend
       sudo -u ${APP_USER} ../.venv/bin/python manage.py migrate
       sudo -u ${APP_USER} ../.venv/bin/python manage.py collectstatic --noinput
       # only needed if you are NOT importing the existing data fixture:
       sudo -u ${APP_USER} ../.venv/bin/python manage.py createsuperuser

  4. Copy existing CVs + data from your dev machine (from the project root):
       powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_vm_assets.ps1
       powershell -NoProfile -ExecutionPolicy Bypass -File scripts\push_assets_to_vm.ps1 -VmHost <VM_IP_OR_DNS> -KeyPath <ssh-key>
       # the push script runs migrate, loaddata and resets PostgreSQL sequences

  5. Start services and enable HTTPS:
       sudo systemctl start cv-backend cv-celery
       sudo certbot --nginx -d ${DOMAIN}
       # after TLS works, set SECURE_SSL_REDIRECT=True in backend/.env and restart cv-backend

  6. Add GitHub repo secrets for CI/CD:
       VM_HOST, VM_USER=${APP_USER}, SSH_PRIVATE_KEY, VM_PORT (optional)
EOF
