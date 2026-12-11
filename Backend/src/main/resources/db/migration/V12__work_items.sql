-- Human and cloud-browser writable business records. Execution status is separate from item status.
CREATE TABLE work_items (
    id VARCHAR(30) PRIMARY KEY,
    created_by VARCHAR(30) NOT NULL REFERENCES users(id),
    assignee_id VARCHAR(30) NOT NULL REFERENCES users(id),
    title VARCHAR(200) NOT NULL,
    body TEXT NOT NULL,
    completion_criteria TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_progress','submitted','completed')),
    investigation_id VARCHAR(30) REFERENCES investigations(id),
    report_id VARCHAR(30) REFERENCES reports(id),
    evidence_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    execution_id VARCHAR(30) REFERENCES agent_executions(id),
    idempotency_key VARCHAR(100) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(created_by, idempotency_key)
);
CREATE INDEX idx_work_items_assignee ON work_items(assignee_id, created_at DESC);
CREATE TABLE work_item_responses (
    id VARCHAR(30) PRIMARY KEY,
    work_item_id VARCHAR(30) NOT NULL REFERENCES work_items(id),
    author_id VARCHAR(30) NOT NULL REFERENCES users(id),
    body TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
