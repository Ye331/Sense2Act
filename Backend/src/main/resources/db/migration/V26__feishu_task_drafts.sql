CREATE TABLE feishu_task_drafts (
 document_id VARCHAR(30) PRIMARY KEY REFERENCES business_documents(id),
 owner_id VARCHAR(30) NOT NULL REFERENCES users(id),
 revision INTEGER NOT NULL DEFAULT 1,
 instruction TEXT NOT NULL,
 document_hash VARCHAR(64) NOT NULL,
 status VARCHAR(20) NOT NULL CHECK (status IN ('queued','running','ready','needs_review')),
 proposal JSONB,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_feishu_task_drafts_queue ON feishu_task_drafts(status,updated_at);
