-- A task is successful only after the saved business record is read back.
CREATE TABLE execution_artifacts (
    id VARCHAR(30) PRIMARY KEY,
    execution_id VARCHAR(30) NOT NULL REFERENCES agent_executions(id),
    artifact_type VARCHAR(30) NOT NULL CHECK (artifact_type = 'business_record'),
    target_system VARCHAR(60) NOT NULL,
    business_record_id VARCHAR(30) NOT NULL REFERENCES work_items(id),
    display_name VARCHAR(200) NOT NULL,
    verification JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(execution_id, business_record_id)
);
CREATE INDEX idx_execution_artifacts_execution ON execution_artifacts(execution_id, created_at);
