CREATE TABLE agent_task_messages (
    id BIGSERIAL PRIMARY KEY,
    execution_id VARCHAR(30) NOT NULL REFERENCES agent_executions(id),
    user_id VARCHAR(30) NOT NULL REFERENCES users(id),
    revision INTEGER NOT NULL,
    content TEXT NOT NULL,
    request_key VARCHAR(80) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(execution_id, request_key)
);
CREATE INDEX idx_agent_task_messages_execution ON agent_task_messages(execution_id,id);
