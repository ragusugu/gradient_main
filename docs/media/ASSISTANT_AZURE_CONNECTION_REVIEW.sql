-- Reviewed and applied after explicit user approval during the 2026-12-11 accuracy audit.
-- Target: gradient-sample-pg-7nh5lh / gradient_media.
CREATE TABLE IF NOT EXISTS public.assistant_outbox (
    owner TEXT NOT NULL,
    kind TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    updated DOUBLE PRECISION NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt DOUBLE PRECISION NOT NULL DEFAULT 0,
    PRIMARY KEY (owner, kind, resource_id)
);
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.assistant_outbox TO gradient_app;
