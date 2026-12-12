-- Local AI1 prototype. Apply only to a disposable PostgreSQL database.
BEGIN;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS rag_local_versions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_key text NOT NULL,
    version_label text NOT NULL,
    filename text NOT NULL,
    pdf_bytes bytea NOT NULL,
    page_count integer NOT NULL CHECK (page_count > 0),
    reviewed_clauses jsonb,
    approved boolean NOT NULL DEFAULT false,
    index_error text,
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'indexed', 'active', 'retired')),
    UNIQUE (document_key, version_label),
    CHECK (status <> 'active' OR approved)
);
ALTER TABLE rag_local_versions ADD COLUMN IF NOT EXISTS index_error text;
CREATE UNIQUE INDEX IF NOT EXISTS rag_local_one_active_version
    ON rag_local_versions(document_key) WHERE status = 'active';
CREATE TABLE IF NOT EXISTS rag_local_clauses (
    version_id bigint NOT NULL REFERENCES rag_local_versions(id),
    position integer NOT NULL,
    ref text NOT NULL,
    page_start integer NOT NULL CHECK (page_start > 0),
    page_end integer NOT NULL CHECK (page_end >= page_start),
    clause_text text NOT NULL,
    embedding vector(1024) NOT NULL,
    PRIMARY KEY (version_id, position)
);
CREATE TABLE IF NOT EXISTS ai_suggestions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    complaint_id bigint NOT NULL REFERENCES complaints(id),
    requested_by bigint NOT NULL REFERENCES users(id),
    status text NOT NULL CHECK (status IN ('succeeded', 'no_relevant_clause')),
    request_text text NOT NULL,
    suggestion_text text,
    embedding_model text NOT NULL,
    chat_model text NOT NULL,
    followed boolean,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_suggestion_clauses (
    suggestion_id bigint NOT NULL REFERENCES ai_suggestions(id),
    version_id bigint NOT NULL,
    position integer NOT NULL,
    similarity double precision NOT NULL,
    cited boolean NOT NULL,
    PRIMARY KEY (suggestion_id, version_id, position),
    FOREIGN KEY (version_id, position) REFERENCES rag_local_clauses(version_id, position)
);
-- why the model cited the clause, and whether the officer found the clause helpful
ALTER TABLE ai_suggestion_clauses ADD COLUMN IF NOT EXISTS reason text;
ALTER TABLE ai_suggestion_clauses ADD COLUMN IF NOT EXISTS helpful boolean;
COMMIT;
