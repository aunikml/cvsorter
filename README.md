# AI-Powered CV Sorting & Candidate Intelligence System

A modular, enterprise platform for **Recruitment Workspace Management**, **multi-channel CV intake** (local single/bulk uploads, Google Drive files/folders, and CSV imports), **unified Markdown conversion**, **Gemini pgvector embeddings**, and **full CV CRUD management**.

---

## Project Structure

```text
cv-intelligence/
├── .venv/                  # Python virtual environment (project root)
├── backend/
│   ├── config/             # Django settings, Celery app, auth & permissions, root URLs
│   ├── apps/
│   │   ├── accounts/       # Login, token/session auth, RBAC roles (admin/recruiter/reviewer), user management
│   │   ├── workspaces/     # RecruitmentWorkspace CRUD, stats, safe archival/deletion
│   │   ├── candidates/     # Candidate & CandidateProfile models, email-safe dedup
│   │   ├── documents/      # Unified ingestion, Google Drive API, CSV import, CRUD APIs
│   │   ├── processing/     # PyMuPDF, python-docx, OCR foundation, Markdown, Celery tasks
│   │   ├── embeddings/     # Section chunking, idempotent Gemini embedding, pgvector storage
│   │   ├── search/         # Search & query embedding contracts
│   │   └── recruitment_ai/ # Phase 3: Conversational JD analyzer, intent interpreter, hybrid retrieval, evaluator & ranking engine
│   ├── media/              # Protected local CV file storage (never publicly exposed)
│   ├── requirements.txt
│   ├── manage.py
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/     # MUI DataGrid collection, Upload Tabs, Workspace dialogs
│   │   ├── pages/          # Dashboard, Workspaces, Workspace Detail, Document Detail, Directory, Settings
│   │   ├── layouts/
│   │   ├── services/
│   │   └── theme/
│   └── package.json
├── scripts/                # PostgreSQL init SQL, VM asset transfer & PowerShell startup helpers
├── deploy/                 # Ubuntu VM deployment: provision, PostgreSQL setup, Nginx, systemd, env template
├── .github/workflows/      # CI tests/build + automatic deploy to the VM on push to main
├── documentation/          # Architecture notes & system design
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Python** 3.11+ (verified with Python 3.14.7)
- **Node.js** 20+ & npm (verified with Node v24.21.0, npm 11.19.0)
- **PostgreSQL** 15+ with the **pgvector** extension installed
- **Redis** server (message broker & result backend for Celery)
- *(Optional)* **Tesseract OCR** for scanned/image-only PDF fallback

---

## Setup Instructions

### 1. Python Virtual Environment

Create and activate `.venv` in `cv-intelligence/`:

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install backend dependencies:
```bash
pip install -r backend/requirements.txt
```

### 2. Environment Variables (`backend/.env`)

Copy `backend/.env.example` to `backend/.env` and configure:
- **Django & PostgreSQL**: `DJANGO_SECRET_KEY`, `DEBUG`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`
- **Gemini Embeddings (Backend Only)**: `GEMINI_API_KEY`, `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`, `GEMINI_EMBEDDING_DIMENSIONS=768`
- **Celery & Redis**: `REDIS_URL=redis://localhost:6379/0`, `CELERY_RESULT_BACKEND=redis://localhost:6379/1`
- **Google Drive API (Backend Only)**:
  - `GOOGLE_DRIVE_AUTH_MODE=service_account` (or `oauth`)
  - For **Service Account**: set `GOOGLE_SERVICE_ACCOUNT_FILE=/absolute/path/to/service-account.json` and share the target Drive files/folders with the service account email.
  - For **OAuth**: set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, and `GOOGLE_DRIVE_OAUTH_TOKEN_FILE`.
  - `GOOGLE_DRIVE_SCOPES=https://www.googleapis.com/auth/drive.readonly`
- **Retention Policy**: `DELETE_ORIGINAL_CV_FILES_ON_DELETE=False`

### 3. PostgreSQL & pgvector Migrations

```bash
psql -U postgres -f scripts/init_pgvector.sql
cd backend
python manage.py migrate
```

### 4. Frontend Setup

```bash
cd frontend
npm install
```

---

## Production Deployment (Ubuntu VM + PostgreSQL)

Production runs as a single Ubuntu 22.04/24.04 VM:

- **Nginx** serves the built React SPA and proxies `/api/`, `/admin/` and `/static/`
- **Gunicorn** (`cv-backend.service`, bound to `127.0.0.1:8000`) runs Django with `config.settings`
- **PostgreSQL 14+/16+ + pgvector** stores relational data and 768-dimension CV embeddings
- **Redis + Celery** (`cv-celery.service`) runs CV extraction, embedding, and recruitment AI tasks
- **Persistent media** at `/var/lib/cv-intelligence/media` (CV files are never committed to Git or served publicly)

Full reference: [`deploy/README.md`](deploy/README.md). Deployment files: `deploy/provision_vm.sh`, `deploy/setup_postgres.sh`, `deploy/env.production.example`, `deploy/nginx/cv-intelligence.conf`, `deploy/systemd/*.service`, `deploy/deploy.sh`, `.github/workflows/ci-cd.yml`, `scripts/export_vm_assets.ps1`, `scripts/push_assets_to_vm.ps1`.

### 1. Provision the VM (one time)

Prerequisites: a fresh Ubuntu 22.04/24.04 VM, a sudo-capable SSH user, and firewall/security-group rules allowing **22, 80, 443** (PostgreSQL `5432`, Redis `6379` and Gunicorn `8000` stay on localhost). Point your domain's DNS A record at the VM if using HTTPS.

```bash
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/aunikml/cvsorter.git /tmp/cvsorter-deploy
sudo DOMAIN=cv.example.com bash /tmp/cvsorter-deploy/deploy/provision_vm.sh
```

`provision_vm.sh` installs Python, Node.js 22, PostgreSQL + pgvector, Redis, Nginx, Tesseract and certbot; creates the `cvapp` system user; clones the repo to `/opt/cv-intelligence`; installs Python dependencies and builds the frontend; installs the systemd units, Nginx site and restricted sudoers rule; and enables/starts PostgreSQL, Redis and Nginx.

### 2. Create the PostgreSQL role, database and pgvector extension

```bash
sudo DB_PASSWORD='<strong-db-password>' bash /opt/cv-intelligence/deploy/setup_postgres.sh
```

The script creates/updates role `cv_app`, creates database `cv_intelligence` owned by it, and runs `CREATE EXTENSION vector` as the `postgres` superuser (pgvector must be enabled by a superuser before Django's `VectorExtension` migration can verify it). It is safe to re-run and supports `DB_NAME=... DB_USER=...` overrides. Manual equivalent:

```sql
CREATE USER cv_app WITH PASSWORD '<strong-db-password>';
CREATE DATABASE cv_intelligence OWNER cv_app;
\c cv_intelligence
CREATE EXTENSION IF NOT EXISTS vector;
```

### 3. Configure environment variables (`backend/.env`)

```bash
sudo -u cvapp cp /opt/cv-intelligence/deploy/env.production.example /opt/cv-intelligence/backend/.env
sudo chmod 600 /opt/cv-intelligence/backend/.env
sudo -u cvapp nano /opt/cv-intelligence/backend/.env
```

Set at minimum:

| Variable | Production value |
|---|---|
| `DEBUG` | `False` |
| `DJANGO_SECRET_KEY` | long random string (`python3 -c "import secrets; print(secrets.token_urlsafe(50))"`) |
| `DJANGO_ALLOWED_HOSTS` | VM domain and/or public IP, comma-separated (e.g. `cv.example.com,203.0.113.10`) |
| `CORS_ALLOWED_ORIGINS` | public origin (e.g. `https://cv.example.com`) |
| `CSRF_TRUSTED_ORIGINS` | same public origin |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` | `cv_intelligence` / `cv_app` / the password from step 2 |
| `DB_HOST` / `DB_PORT` | `127.0.0.1` / `5432` |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` |
| `CELERY_RESULT_BACKEND` | `redis://127.0.0.1:6379/1` |
| `GEMINI_API_KEY` | your Gemini API key (backend-only, never exposed to the frontend) |
| `MEDIA_ROOT` | `/var/lib/cv-intelligence/media` |
| `SECURE_SSL_REDIRECT` | `False` until HTTPS works, then `True` |

Google Drive (optional): copy the service-account JSON to `/etc/cv-intelligence/google-drive-sa.json`, then `sudo chown root:cvapp ... && sudo chmod 640 ...`. The deploy script never overwrites `backend/.env` (it is git-ignored).

### 4. Initialise the database and static files

```bash
cd /opt/cv-intelligence/backend
sudo -u cvapp ../.venv/bin/python manage.py migrate
sudo -u cvapp ../.venv/bin/python manage.py collectstatic --noinput
```

Migrations create the schema, the pgvector extension check, the HNSW embedding index and the new mandatory-JD fields. On a fresh database without imported data, create the first admin user (skip this if importing the existing data fixture in step 5, which already includes the current users):

```bash
sudo -u cvapp ../.venv/bin/python manage.py createsuperuser
```

### 5. Import the existing CVs and data to PostgreSQL (optional, one time)

Existing CV files and the local data fixture contain personal data, so they are **not** in Git (the repo is public). Build the private bundle on the dev machine and push it to the VM (from the project root `D:\cv_sort\cv-intelligence`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_vm_assets.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\push_assets_to_vm.ps1 -VmHost <VM_IP_OR_DOMAIN> -VmUser cvapp -KeyPath <path-to-ssh-key>
```

The push script:
1. copies the CV files into `/var/lib/cv-intelligence/media/cvs/` on the VM,
2. runs `manage.py migrate` and `manage.py loaddata data_fixture.json` against the VM's PostgreSQL database,
3. runs `manage.py reset_sequences` so PostgreSQL ID sequences continue after the fixture's explicit primary keys. Without this, creating new users or integer-keyed rows later fails with duplicate-key errors.

Use `-SkipData` or `-SkipMedia` with `export_vm_assets.ps1` to bundle only CV files or only the fixture. `data_fixture.json` is meant for initial import into a fresh database; on a live server use `pg_dump`/`pg_restore` instead of re-running `loaddata`.

### 6. Start services and enable HTTPS

```bash
sudo systemctl enable --now postgresql redis-server nginx
sudo systemctl enable --now cv-backend cv-celery
sudo systemctl status cv-backend cv-celery --no-pager
curl -I http://127.0.0.1/
```

HTTPS with Let's Encrypt (domain must already point to the VM and port 80 must be reachable):

```bash
sudo certbot --nginx -d cv.example.com
```

After TLS works, set `SECURE_SSL_REDIRECT=True` in `/opt/cv-intelligence/backend/.env` and run `sudo systemctl restart cv-backend`. Then check:
- App: `https://cv.example.com`
- API docs (Swagger): `https://cv.example.com/api/docs/`
- Django admin: `https://cv.example.com/admin/`

### 7. Automatic deployment via GitHub Actions (CI/CD)

Workflow: `.github/workflows/ci-cd.yml`

- **CI** on every push/PR: Django checks + full backend test suite (SQLite test profile), a PostgreSQL 16 + pgvector migration check (`migrate` + `reset_sequences` against a `pgvector/pgvector:pg16` service container), and frontend production build.
- **CD** on push to `main` after CI passes: SSH into the VM and runs `/opt/cv-intelligence/deploy/deploy.sh` (fast-forward repo to `origin/main`, install Python dependencies, `migrate`, `collectstatic`, build the frontend, restart `cv-backend` and `cv-celery`, reload Nginx).

Add these repository secrets under **GitHub → Settings → Secrets and variables → Actions**:

| Secret | Value |
|---|---|
| `VM_HOST` | VM public IP or hostname |
| `VM_USER` | `cvapp` |
| `SSH_PRIVATE_KEY` | private key whose public key is in `/home/cvapp/.ssh/authorized_keys` on the VM |
| `VM_PORT` | optional, defaults to `22` |

If `VM_HOST`/`SSH_PRIVATE_KEY` are not configured, the deploy job is skipped and CI still runs.

### 8. Operations and troubleshooting

- **Updates:** push to `main` (auto-deploy), or on the VM run `bash /opt/cv-intelligence/deploy/deploy.sh` as `cvapp`.
- **Logs:** `journalctl -u cv-backend -f`, `journalctl -u cv-celery -f`, `journalctl -u nginx -f`; app logs in `/opt/cv-intelligence/backend/logs/`.
- **Backups:** database `sudo -u postgres pg_dump cv_intelligence | gzip > backup-$(date +%F).sql.gz`; CV files `sudo tar -czf media-$(date +%F).tar.gz -C /var/lib/cv-intelligence media`.
- **Security:** keep only ports 22/80/443 open; PostgreSQL, Redis and Gunicorn are bound to localhost; `/media/` is not served by Nginx (downloads use authenticated `/api/documents/<id>/download/`).
- **`extension "vector" is not available`** during migrate: install the pgvector package (done by `provision_vm.sh`) and run `setup_postgres.sh` as root.
- **`permission denied for schema public`** during migrate: run `setup_postgres.sh` (grants ownership/privileges to `cv_app`).
- **Duplicate-key error on `auth_user` after fixture import:** run `cd /opt/cv-intelligence/backend && sudo -u cvapp ../.venv/bin/python manage.py reset_sequences` (already called by `push_assets_to_vm.ps1`).
- **400/CSRF errors or `DisallowedHost`:** make sure `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` match the domain/IP you use, then `sudo systemctl restart cv-backend`.
- **502 Bad Gateway:** check `journalctl -u cv-backend -n 100 --no-pager` and `/opt/cv-intelligence/backend/logs/application.log`.

---

## Running the Application Locally

### 1. Django Backend API
```bash
cd backend
python manage.py runserver 0.0.0.0:8000
```
- Swagger UI: `http://localhost:8000/api/docs/`
- ReDoc: `http://localhost:8000/api/redoc/`

### 2. Celery Worker
```powershell
cd backend
celery -A config worker -l info --pool=solo
```
*(Omit `--pool=solo` on Linux/macOS.)*

### 3. React Frontend Dashboard
```bash
cd frontend
npm run dev
```
Open `http://localhost:5173`.

---

## Running Tests

**Full test suite using the local SQLite + eager-Celery test profile (no Postgres/Redis required):**
```bash
cd backend
python manage.py test apps.recruitment_ai.tests apps.accounts.tests apps.workspaces.tests apps.documents.tests apps.processing.tests apps.embeddings.tests apps.search.tests --settings=config.settings_local_sqlite -v 2
```

**Core unit suite (runs without a live database):**
```bash
cd backend
python manage.py test apps.documents.tests apps.processing.tests apps.embeddings.tests apps.search.tests -v 2
```

**Full PostgreSQL + pgvector integration suite (requires PostgreSQL + pgvector running):**
```bash
cd backend
python manage.py test apps.accounts.tests apps.workspaces.tests -v 2
```

**Frontend production build:**
```bash
cd frontend
npm run build
```

---

## Authentication & RBAC Roles

- **Admin (`admin`)**: Full access — User Management (`/users`), System Settings (`/settings`), Workspace creation/editing/deletion, CV upload/CRUD. (`manage.py createsuperuser` automatically receives the `admin` role.)
- **Recruiter (`recruiter`)**: Create/edit/archive workspaces, upload/import CVs (Local, Google Drive, CSV), edit/delete/retry/reprocess CVs, export CSV.
- **Reviewer (`reviewer`)**: Read-only access to Workspaces, Candidate Directory, CV Collection, Markdown previews, Processing Activity, and original CV downloads.
