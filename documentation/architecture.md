# Architecture Overview — Phase 2 Intake, Markdown & Vectorization

## Domain Apps (`backend/apps/`)

1. **`workspaces`**: `RecruitmentWorkspace` entity with auto-generated reference numbers (`REC-YYYYMMDD-XXXXXX`), lifecycle statuses (`draft`, `active`, `on_hold`, `closed`, `archived`), workspace dashboard statistics, and safe soft-deletion that preserves original CV files on storage.
2. **`candidates`**: Manages `Candidate` records and versioned `CandidateProfile` snapshots. Deduplicates strictly on validated normalized email; flags ambiguous identical names (`ambiguous_name_match`) for manual review without automatically merging distinct individuals.
3. **`documents`**: Unified ingestion pipeline (`DocumentIngestionService`) serving:
   - Method A: Individual local PDF/DOCX upload & Google Drive file link
   - Method B: Bulk local PDF/DOCX upload & Google Drive folder import (paginated, optional nested folders)
   - Method C: CSV-based Google Drive import (10-row preview, flexible URL column auto-detection + manual mapping, metadata & candidate contact preservation)
   Supports full CRUD (`PATCH` candidate info or replace file, soft `DELETE`, `retry`, `reprocess`, bulk actions, and CSV export).
4. **`processing`**: Asynchronous Celery pipeline (`process_document_task`) using `PyMuPDF`, `python-docx`, and `pytesseract` OCR fallback, lossless structured Markdown conversion (`CVContent`), and per-document error isolation (`ProcessingLog`, `ImportBatch`).
5. **`embeddings`**: Section-based chunking (`SectionChunker`) and idempotent Gemini vector generation (`EmbeddingService`) stored in `CVChunk` with `workspace`, `candidate`, and `document` foreign keys plus `pgvector` `HnswIndex`.
6. **`search`**: Search & query embedding contracts.
7. **`recruitment_ai`** (Phase 3): Conversational AI Recruitment Assistant & Intelligent CV Sorting Engine (`JDAnalysis`, `RecruitmentConversation`, `ConversationMessage`, `SearchSession`, `SearchResultSet`, `RankedCandidate`, `CandidateEvaluationCache`). Separates Gemini Flash JD analysis, structured intent classification (`IntentInterpreterService`), hybrid candidate retrieval (`CandidateRetrieverService` with pgvector + Postgres FTS and local SQLite NumPy/lexical fallback), evidence-based candidate evaluation (`CandidateEvaluatorService`), deterministic weighted scoring (`RankingEngine`), and grounded response generation (`ResponseGeneratorService`).
