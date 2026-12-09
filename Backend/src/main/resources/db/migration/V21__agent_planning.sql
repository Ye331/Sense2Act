CREATE TABLE agent_plans (
    execution_id VARCHAR(30) PRIMARY KEY REFERENCES agent_executions(id) ON DELETE CASCADE,
    state VARCHAR(30) NOT NULL DEFAULT 'queued',
    revision INTEGER NOT NULL DEFAULT 1,
    tool_count INTEGER NOT NULL DEFAULT 0,
    source_hash VARCHAR(64),
    plan JSONB NOT NULL DEFAULT '{}'::jsonb,
    requirements JSONB NOT NULL DEFAULT '{}'::jsonb,
    assessment JSONB NOT NULL DEFAULT '{}'::jsonb,
    draft JSONB NOT NULL DEFAULT '{}'::jsonb,
    binding JSONB NOT NULL DEFAULT '{}'::jsonb,
    followup_id VARCHAR(30) REFERENCES investigations(id),
    followup_report_id VARCHAR(30) REFERENCES reports(id),
    error TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE agent_plan_events (
    id BIGSERIAL PRIMARY KEY,
    execution_id VARCHAR(30) NOT NULL REFERENCES agent_plans(execution_id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    phase VARCHAR(50) NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agent_plan_events_task ON agent_plan_events(execution_id,id);
CREATE TABLE agent_plan_versions (
    execution_id VARCHAR(30) NOT NULL REFERENCES agent_plans(execution_id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    snapshot JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY(execution_id,revision)
);
