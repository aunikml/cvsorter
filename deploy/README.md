# Ubuntu VM Deployment Guide

Native deployment: **Nginx + Gunicorn + systemd + PostgreSQL/pgvector + Redis + Celery**, with GitHub Actions CI/CD and a private asset bundle for the existing CVs.

> Existing CV files and the local database contain personal data. They are **not** stored in Git (the GitHub repo is public). They are transferred separately over SSH using the bundle scripts.

## 1. Provision the VM (once)

On a fresh Ubuntu 22.04/24.04 VM:

```bash
git clone https://github.com/aunikml/cvsorter.git /tmp/cvsorter-deploy
sudo DOMAIN=cv.example.com bash /tmp/cvsorter-deploy/deploy/provision_vm.sh
```

The script:
- installs Python, Node 22, PostgreSQL + pgvector, Redis, Nginx, Tesseract
- creates the `cvapp` system user and `/opt/cv-intelligence`, `/var/lib/cv-intelligence/media`
- clones the repo to `/opt/cv-intelligence`, installs Python deps and builds the frontend
- installs `cv-backend.service`, `cv-celery.service`, the Nginx site, and a restricted sudoers rule for deploys

## 2. Configure database, secrets and Google credentials

Create the PostgreSQL role/database and pgvector extension:

```bash
sudo -u postgres psql -c "CREATE USER cv_app WITH PASSWORD '<db-password>';"
sudo -u postgres psql -c "CREATE DATABASE cv_intelligence OWNER cv_app;"
sudo -u postgres psql -d cv_intelligence -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

Create the environment file:

```bash
sudo -u cvapp cp /opt/cv-intelligence/deploy/env.production.example /opt/cv-intelligence/backend/.env
sudo chmod 600 /opt/cv-intelligence/backend/.env
sudo -u cvapp nano /opt/cv-intelligence/backend/.env
```

Set at minimum: `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `DB_PASSWORD`, `GEMINI_API_KEY`, and `MEDIA_ROOT=/var/lib/cv-intelligence/media`.

Google Drive (optional): copy the service-account JSON to `/etc/cv-intelligence/google-drive-sa.json` and run:

```bash
sudo chown root:cvapp /etc/cv-intelligence/google-drive-sa.json
sudo chmod 640 /etc/cv-intelligence/google-drive-sa.json
```

## 3. Initialise database and static files

```bash
cd /opt/cv-intelligence/backend
sudo -u cvapp ../.venv/bin/python manage.py migrate
sudo -u cvapp ../.venv/bin/python manage.py collectstatic --noinput
# Only if you are NOT importing the existing data fixture in step 4:
sudo -u cvapp ../.venv/bin/python manage.py createsuperuser
```

> The existing data fixture already includes the current Django user account(s); skip `createsuperuser` when importing it to avoid a username conflict.

## 4. Transfer the existing CVs and data to the VM

From the development machine (project root `D:\cv_sort\cv-intelligence`):

```powershell
# Builds deploy_artifacts/cv_assets_bundle.tar.gz with:
#   - cvs/ : all 421 uploaded CV files from backend/media/cvs (~139 MB)
#   - data_fixture.json : workspaces, candidates, documents, extracted content, chunks/embeddings, conversations, etc.
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_vm_assets.ps1

# Upload + extract CVs into /var/lib/cv-intelligence/media/cvs and load data into PostgreSQL
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\push_assets_to_vm.ps1 -VmHost <VM_IP_OR_DNS> -VmUser cvapp -KeyPath <path-to-ssh-key>
```

Options:
- `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_vm_assets.ps1 -SkipData` → CV files only (no database fixture)
- `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_vm_assets.ps1 -SkipMedia` → data fixture only
- The fixture is intended for the initial import on a fresh database. Re-running `loaddata` updates existing primary keys; for an already-live server, back up PostgreSQL instead (`pg_dump`).

## 5. Start services and enable HTTPS

```bash
sudo systemctl start cv-backend cv-celery
sudo systemctl status cv-backend cv-celery
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d cv.example.com
```

After TLS works, set `SECURE_SSL_REDIRECT=True` in `/opt/cv-intelligence/backend/.env` and run `sudo systemctl restart cv-backend`.

Open only SSH, 80 and 443 in the VM firewall; PostgreSQL, Redis and Gunicorn are bound to localhost.

## 6. GitHub Actions CI/CD

Workflow: `.github/workflows/ci-cd.yml`

- **CI** on every push/PR: backend tests (SQLite test profile) + frontend production build.
- **CD** on push to `main` after CI passes: SSHes into the VM and runs `/opt/cv-intelligence/deploy/deploy.sh` (git pull, pip install, migrate, collectstatic, npm build, restart services).

Add these repository secrets under **GitHub → Settings → Secrets and variables → Actions**:

| Secret | Value |
|---|---|
| `VM_HOST` | VM public IP or hostname |
| `VM_USER` | `cvapp` (or your deploy user) |
| `SSH_PRIVATE_KEY` | Private key whose public key is in `/home/cvapp/.ssh/authorized_keys` on the VM |
| `VM_PORT` | optional, defaults to `22` |

Generate a deploy key locally and authorise it on the VM:

```bash
sudo -u cvapp mkdir -p /home/cvapp/.ssh
# append the public key to /home/cvapp/.ssh/authorized_keys (chmod 600, owner cvapp)
```

## 7. Operations

- **Backups:** `pg_dump -U cv_app cv_intelligence | gzip > backup.sql.gz` and back up `/var/lib/cv-intelligence/media/`.
- **Logs:** `journalctl -u cv-backend -f`, `journalctl -u cv-celery -f`, `/opt/cv-intelligence/backend/logs/`.
- **Updates:** merge/push to `main`; GitHub Actions deploys automatically (or run `bash /opt/cv-intelligence/deploy/deploy.sh` on the VM).
- **Protected CV files:** `/media/` is intentionally not exposed by Nginx; downloads go through authenticated `/api/documents/<id>/download/`.
