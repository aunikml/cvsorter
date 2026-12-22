#!/usr/bin/env bash
# Creates the PostgreSQL role, database and pgvector extension for CV Intelligence.
#
# Run on the Ubuntu VM after deploy/provision_vm.sh (as root/sudo):
#   sudo DB_PASSWORD='<strong-db-password>' bash /opt/cv-intelligence/deploy/setup_postgres.sh
#
# If DB_PASSWORD is omitted, the script reads it from the backend .env file
# (ENV_FILE, default /opt/cv-intelligence/backend/.env).
# Optional overrides: DB_NAME (default cv_intelligence), DB_USER (default cv_app).
#
# Safe to re-run: the role password/ownership and extension are updated idempotently.
set -euo pipefail

ENV_FILE="${ENV_FILE:-/opt/cv-intelligence/backend/.env}"
DB_NAME="${DB_NAME:-cv_intelligence}"
DB_USER="${DB_USER:-cv_app}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run with sudo: sudo DB_PASSWORD='<password>' bash $0" >&2
  exit 1
fi

if [[ -z "${DB_PASSWORD:-}" && -f "${ENV_FILE}" ]]; then
  DB_PASSWORD="$(grep -E '^DB_PASSWORD=' "${ENV_FILE}" | tail -n 1 | cut -d= -f2- | tr -d '\r' || true)"
  # Strip optional surrounding quotes from the .env value
  DQ='"'
  SQ="'"
  DB_PASSWORD="${DB_PASSWORD#"$DQ"}"
  DB_PASSWORD="${DB_PASSWORD%"$DQ"}"
  DB_PASSWORD="${DB_PASSWORD#"$SQ"}"
  DB_PASSWORD="${DB_PASSWORD%"$SQ"}"
fi

if [[ -z "${DB_PASSWORD:-}" || "${DB_PASSWORD}" == "replace-with-strong-db-password" ]]; then
  echo "DB_PASSWORD is not set. Pass DB_PASSWORD='<strong-password>' or configure ${ENV_FILE} first." >&2
  exit 1
fi

if [[ ! "${DB_NAME}" =~ ^[A-Za-z_][A-Za-z0-9_]*$ || ! "${DB_USER}" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
  echo "DB_NAME and DB_USER must be simple SQL identifiers (letters, digits, underscores)." >&2
  exit 1
fi

if ! command -v psql >/dev/null 2>&1; then
  echo "psql not found. Install PostgreSQL first (deploy/provision_vm.sh does this)." >&2
  exit 1
fi

if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_available_extensions WHERE name = 'vector'" | grep -q 1; then
  echo "pgvector extension is not installed on this PostgreSQL server." >&2
  echo "Install it (e.g. apt-get install postgresql-\$(pg_lsclusters -h | awk 'NR==1 {print \$1}')-pgvector) and re-run." >&2
  exit 1
fi

echo "[postgres] ensuring role '${DB_USER}' exists"
sudo -u postgres psql -v ON_ERROR_STOP=1 -q \
  -v db_user="${DB_USER}" -v db_pass="${DB_PASSWORD}" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'db_user', :'db_pass')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'db_user')
\gexec
SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', :'db_user', :'db_pass')
\gexec
SQL

if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname = '${DB_NAME}'" | grep -q 1; then
  echo "[postgres] creating database '${DB_NAME}' owned by '${DB_USER}'"
  sudo -u postgres psql -v ON_ERROR_STOP=1 -q -c "CREATE DATABASE \"${DB_NAME}\" OWNER \"${DB_USER}\";"
else
  echo "[postgres] database '${DB_NAME}' already exists; updating owner and grants"
fi

echo "[postgres] enabling pgvector extension in '${DB_NAME}'"
sudo -u postgres psql -v ON_ERROR_STOP=1 -q -d "${DB_NAME}" <<SQL
CREATE EXTENSION IF NOT EXISTS vector;
ALTER DATABASE "${DB_NAME}" OWNER TO "${DB_USER}";
GRANT ALL PRIVILEGES ON DATABASE "${DB_NAME}" TO "${DB_USER}";
GRANT ALL ON SCHEMA public TO "${DB_USER}";
SQL

echo "[postgres] done: database=${DB_NAME} user=${DB_USER} extension=vector"
