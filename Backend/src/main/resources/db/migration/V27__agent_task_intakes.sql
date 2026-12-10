CREATE TABLE agent_task_intakes (
 id VARCHAR(30) PRIMARY KEY,
 owner_id VARCHAR(30) NOT NULL REFERENCES users(id),
 report_id VARCHAR(30) NOT NULL REFERENCES reports(id),
 kind VARCHAR(20) NOT NULL CHECK (kind IN ('document','feishu')),
 instruction TEXT NOT NULL,
 answers JSONB NOT NULL DEFAULT '[]'::jsonb,
 revision INTEGER NOT NULL DEFAULT 1,
 source_hash VARCHAR(64) NOT NULL,
 status VARCHAR(20) NOT NULL CHECK (status IN ('queued','running','awaiting_input','ready','needs_review','consumed')),
 proposal JSONB,
 request_key VARCHAR(100) NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(owner_id,request_key)
);
CREATE INDEX idx_agent_task_intakes_queue ON agent_task_intakes(status,updated_at);
ALTER TABLE feishu_task_exports ALTER COLUMN document_id DROP NOT NULL;
ALTER TABLE feishu_task_exports ADD COLUMN intake_id VARCHAR(30) UNIQUE REFERENCES agent_task_intakes(id);
ALTER TABLE feishu_task_exports ADD CONSTRAINT chk_feishu_task_source
 CHECK ((document_id IS NOT NULL AND intake_id IS NULL) OR (document_id IS NULL AND intake_id IS NOT NULL));
