-- Initialize PostgreSQL database and pgvector extension for CV Intelligence
-- Run as a PostgreSQL superuser (e.g. psql -U postgres -f scripts/init_pgvector.sql)

CREATE DATABASE cv_intelligence;
\c cv_intelligence;
CREATE EXTENSION IF NOT EXISTS vector;
