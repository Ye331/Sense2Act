-- Durable user intents. Cloud dispatch remains disabled until runtime integration is validated.
CREATE TABLE agent_executions (
    id VARCHAR(30) PRIMARY KEY,
    requested_by VARCHAR(30) NOT NULL REFERENCES users(id),
    report_id VARCHAR(30) NOT NULL REFERENCES reports(id),
    instruction TEXT NOT NULL,
    idempotency_key VARCHAR(100) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    context_snapshot JSONB NOT NULL,
    authorization_snapshot JSONB NOT NULL,
    execution_environment VARCHAR(30) NOT NULL DEFAULT 'cloud_browser',
    status VARCHAR(30) NOT NULL CHECK (status IN ('queued','running','waiting_investigation','waiting_user','verifying','succeeded','failed','cancelled')),
    outcome VARCHAR(40),
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(requested_by, idempotency_key)
);
CREATE INDEX idx_agent_executions_owner ON agent_executions(requested_by, created_at);
CREATE TABLE execution_events (
    execution_id VARCHAR(30) NOT NULL REFERENCES agent_executions(id),
    seq INTEGER NOT NULL,
    phase VARCHAR(40) NOT NULL,
    summary TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY(execution_id, seq)
);
