-- Step-18: a keywords column next to the vector, for keyword search (hybrid search).
-- Run once on the dev database (Neon SQL editor), and add the same lines to db/schema.sql.

-- keywords: the chunk's words, ready for Postgres full-text search.
-- rag/ingest.py fills it (normalized text, e.g. NP-20 -> np20, turned into a tsvector).
-- Chunks already in the table stay empty here until you re-ingest: uv run rag/ingest.py
alter table document_chunks add column keywords tsvector;

-- GIN: the index for full-text search, so keyword search stays fast with many rows.
create index document_chunks_keywords_idx on document_chunks using gin (keywords);
