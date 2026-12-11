CREATE TABLE feishu_task_exports (
 id VARCHAR(30) PRIMARY KEY,
 document_id VARCHAR(30) NOT NULL UNIQUE REFERENCES business_documents(id),
 owner_id VARCHAR(30) NOT NULL REFERENCES users(id),
 grant_snapshot JSONB NOT NULL,
 authorization_hash VARCHAR(64) NOT NULL,
 client_token VARCHAR(80) NOT NULL UNIQUE,
 status VARCHAR(20) NOT NULL CHECK (status IN ('queued','running','needs_review','verified')),
 task_guid VARCHAR(100) UNIQUE,
 readback JSONB,
 last_error VARCHAR(100),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_feishu_task_exports_queue ON feishu_task_exports(status,created_at);
