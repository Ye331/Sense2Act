CREATE TABLE media_review_jobs (
    id VARCHAR(30) PRIMARY KEY,
    owner_id VARCHAR(30) NOT NULL REFERENCES users(id),
    report_id VARCHAR(30) NOT NULL REFERENCES reports(id),
    title VARCHAR(200) NOT NULL,
    candidate BYTEA NOT NULL,
    reference BYTEA,
    state VARCHAR(20) NOT NULL DEFAULT 'queued',
    error TEXT,
    result_id VARCHAR(30) REFERENCES media_reviews(id),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE process_heartbeats (name VARCHAR(40) PRIMARY KEY, updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
