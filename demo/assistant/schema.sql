CREATE SCHEMA IF NOT EXISTS assistant;

CREATE TABLE IF NOT EXISTS assistant.sources (
    id text PRIMARY KEY,
    partition text NOT NULL,
    version text NOT NULL,
    content_hash text NOT NULL,
    payload jsonb NOT NULL,
    blob_key text NOT NULL,
    profile text NOT NULL,
    updated timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, partition)
);
CREATE TABLE IF NOT EXISTS assistant.embeddings (
    id text PRIMARY KEY,
    partition text NOT NULL,
    profile text NOT NULL,
    input_hash text NOT NULL,
    dimensions integer NOT NULL CHECK (dimensions BETWEEN 1 AND 4096),
    embedding vector NOT NULL,
    input_tokens bigint NOT NULL CHECK(input_tokens >= 0),
    cost_usd numeric,
    created timestamptz NOT NULL DEFAULT now(),
    CHECK (vector_dims(embedding) = dimensions),
    UNIQUE (partition, profile, input_hash),
    UNIQUE (id, partition)
);
CREATE TABLE IF NOT EXISTS assistant.chunks (
    id text PRIMARY KEY,
    partition text NOT NULL,
    source_id text NOT NULL,
    parent_id text NOT NULL,
    text text NOT NULL,
    parent_text text NOT NULL,
    embedding_id text NOT NULL,
    search tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    FOREIGN KEY(source_id, partition) REFERENCES assistant.sources(id, partition) ON DELETE CASCADE,
    FOREIGN KEY(embedding_id, partition) REFERENCES assistant.embeddings(id, partition)
);
CREATE TABLE IF NOT EXISTS assistant.conversations (
    id text PRIMARY KEY,
    partition text NOT NULL,
    messages jsonb NOT NULL DEFAULT '[]'::jsonb,
    updated timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS assistant_source_scope ON assistant.sources(partition);
CREATE INDEX IF NOT EXISTS assistant_embedding_scope ON assistant.embeddings(partition, profile);
CREATE INDEX IF NOT EXISTS assistant_chunk_search ON assistant.chunks USING gin(search);
CREATE INDEX IF NOT EXISTS assistant_chunk_source ON assistant.chunks(source_id, partition);

ALTER TABLE assistant.sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant.sources FORCE ROW LEVEL SECURITY;
ALTER TABLE assistant.embeddings ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant.embeddings FORCE ROW LEVEL SECURITY;
ALTER TABLE assistant.chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant.chunks FORCE ROW LEVEL SECURITY;
ALTER TABLE assistant.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant.conversations FORCE ROW LEVEL SECURITY;

DO $$
DECLARE target text;
BEGIN
    FOREACH target IN ARRAY ARRAY['sources','embeddings','chunks','conversations'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='assistant' AND tablename=target AND policyname='scope_partition') THEN
            EXECUTE format('CREATE POLICY scope_partition ON assistant.%I USING (partition IN (SELECT jsonb_array_elements_text(COALESCE(NULLIF(current_setting(''assistant.partitions'', true), ''''), ''[]'')::jsonb))) WITH CHECK (partition IN (SELECT jsonb_array_elements_text(COALESCE(NULLIF(current_setting(''assistant.partitions'', true), ''''), ''[]'')::jsonb)))', target);
        END IF;
    END LOOP;
END $$;
