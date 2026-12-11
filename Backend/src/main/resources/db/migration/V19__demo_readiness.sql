CREATE TABLE execution_workers (
    owner_id VARCHAR(30) PRIMARY KEY REFERENCES users(id),
    state VARCHAR(30) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE media_reviews (
    id VARCHAR(30) PRIMARY KEY,
    report_id VARCHAR(30) NOT NULL REFERENCES reports(id),
    title VARCHAR(200) NOT NULL,
    result JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
