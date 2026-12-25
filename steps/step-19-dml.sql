-- Step-19: chunks the judge flags at ingestion are kept, but quarantined: the search never sees them.
-- Run once on the dev database (Neon SQL editor), and add the same lines to db/schema.sql.

alter table document_chunks
    add column quarantined       boolean not null default false,  -- true: the search skips it
    add column quarantined_reason text;                            -- the judge's reason, null when clean
