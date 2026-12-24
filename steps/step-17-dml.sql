-- Step-17: the clinic's documents, cut into chunks, with one vector per chunk (RAG).
-- Run once on the dev database (Neon SQL editor), and add the same lines to db/schema.sql.

-- pgvector: lets Postgres store vectors and find the closest ones.
create extension if not exists vector;

drop table if exists document_chunks cascade;

-- One row per chunk. source + page say exactly where the text came from.
create table document_chunks (
    id              bigint generated always as identity primary key,
    source          text not null,            -- the file name, e.g. appointment-policy.pdf
    page            int  not null,            -- page number in the PDF, starting at 1
    chunk_index     int  not null,            -- the chunk's position in the file, starting at 0
    content         text not null,            -- the chunk's text
    embedding       vector(1536) not null,    -- text-embedding-3-small gives 1536 numbers
    created_at      timestamptz not null default now(),
    created_by      bigint not null references users (id),
    updated_at      timestamptz not null default now(),
    updated_by      bigint not null references users (id),
    void_sw         boolean not null default false
);

-- Delete and re-ingest one file by its name.
create index document_chunks_source_idx on document_chunks (source);

-- HNSW: a shortcut to the closest vectors, so the search stays fast with many rows.
-- vector_cosine_ops: we compare vectors by cosine distance (the <=> operator).
create index document_chunks_embedding_idx on document_chunks
    using hnsw (embedding vector_cosine_ops);
