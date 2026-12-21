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
├── scripts/                # PostgreSQL init SQL & PowerShell startup helpers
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
