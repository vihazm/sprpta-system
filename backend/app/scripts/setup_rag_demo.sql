-- Run against a local fictional demo database with pgvector installed.
BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS demo_policy_clauses (
    clause_id text PRIMARY KEY,
    clause_text text NOT NULL,
    page_number integer NOT NULL CHECK (page_number > 0),
    embedding vector(1024) NOT NULL,
    active boolean NOT NULL DEFAULT false
);

COMMIT;
