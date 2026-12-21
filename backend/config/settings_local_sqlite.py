"""
Opt-in local development & test settings using SQLite and eager Celery tasks.

Use this profile ONLY when testing locally without PostgreSQL/pgvector or Redis:
    python manage.py test --settings=config.settings_local_sqlite
    python manage.py migrate --settings=config.settings_local_sqlite
    python manage.py runserver --settings=config.settings_local_sqlite

Production and staging deployments MUST continue using `config.settings`
with PostgreSQL + pgvector and Redis + Celery.
"""

import os

os.environ.setdefault("DEBUG", "True")

from django.contrib.postgres.indexes import PostgresIndex
from django.db.backends.base.schema import BaseDatabaseSchemaEditor

from .settings import *  # noqa: F401, F403

DEBUG = True

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",  # noqa: F405
        "OPTIONS": {
            "timeout": 30,
        },
    }
}

# Execute Celery tasks synchronously in-process so Redis/worker aren't required locally
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = False

# Allow migrations containing PostgreSQL-only indexes (HnswIndex) to apply on SQLite
_orig_create_sql = PostgresIndex.create_sql
_orig_remove_sql = PostgresIndex.remove_sql
_orig_execute = BaseDatabaseSchemaEditor.execute


def _sqlite_safe_create_sql(self, model, schema_editor, using="", **kwargs):
    if schema_editor.connection.vendor != "postgresql":
        return ""
    return _orig_create_sql(self, model, schema_editor, using=using, **kwargs)


def _sqlite_safe_remove_sql(self, model, schema_editor, **kwargs):
    if schema_editor.connection.vendor != "postgresql":
        return ""
    return _orig_remove_sql(self, model, schema_editor, **kwargs)


def _sqlite_safe_execute(self, sql, params=()):
    if self.connection.vendor != "postgresql" and not str(sql).strip():
        return
    return _orig_execute(self, sql, params)


PostgresIndex.create_sql = _sqlite_safe_create_sql
PostgresIndex.remove_sql = _sqlite_safe_remove_sql
BaseDatabaseSchemaEditor.execute = _sqlite_safe_execute
