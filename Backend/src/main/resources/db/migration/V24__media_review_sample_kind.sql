ALTER TABLE media_review_jobs
    ADD COLUMN sample_kind VARCHAR(30) NOT NULL DEFAULT 'source_clip'
    CHECK (sample_kind IN ('source_clip', 'controlled_test'));
