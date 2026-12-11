ALTER TABLE agent_executions ADD COLUMN root_execution_id VARCHAR(30) REFERENCES agent_executions(id);
ALTER TABLE agent_executions ADD COLUMN parent_document_id VARCHAR(30) REFERENCES business_documents(id);
ALTER TABLE agent_executions ADD COLUMN base_document_version INTEGER;
ALTER TABLE agent_executions ADD COLUMN base_document_hash VARCHAR(64);
CREATE INDEX idx_agent_revision_root ON agent_executions(root_execution_id,created_at DESC) WHERE root_execution_id IS NOT NULL;
CREATE UNIQUE INDEX idx_agent_revision_active ON agent_executions(root_execution_id)
 WHERE root_execution_id IS NOT NULL AND status IN ('waiting_user','queued','running','verifying');

CREATE TABLE agent_conversations (
 root_execution_id VARCHAR(30) PRIMARY KEY REFERENCES agent_executions(id),
 owner_id VARCHAR(30) NOT NULL REFERENCES users(id),
 report_id VARCHAR(30) REFERENCES reports(id),
 document_id VARCHAR(30) REFERENCES business_documents(id),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO agent_conversations(root_execution_id,owner_id,report_id,document_id)
 SELECT e.id,e.requested_by,e.report_id,d.id FROM agent_executions e
 LEFT JOIN business_documents d ON d.execution_id=e.id;

CREATE TABLE agent_conversation_messages (
 id BIGSERIAL PRIMARY KEY,
 root_execution_id VARCHAR(30) NOT NULL REFERENCES agent_conversations(root_execution_id),
 execution_id VARCHAR(30) NOT NULL REFERENCES agent_executions(id),
 role VARCHAR(12) NOT NULL CHECK (role IN ('user','agent')),
 content TEXT NOT NULL,
 request_key VARCHAR(100),
 plan_revision INTEGER,
 document_version INTEGER,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_agent_conversation_request ON agent_conversation_messages(root_execution_id,request_key) WHERE request_key IS NOT NULL;
CREATE INDEX idx_agent_conversation_order ON agent_conversation_messages(root_execution_id,id);
INSERT INTO agent_conversation_messages(root_execution_id,execution_id,role,content,created_at)
 SELECT id,id,'user',instruction,created_at FROM agent_executions;
INSERT INTO agent_conversation_messages(root_execution_id,execution_id,role,content,request_key,plan_revision,created_at)
 SELECT execution_id,execution_id,'user',content,request_key,revision,created_at FROM agent_task_messages;

ALTER TABLE business_documents ADD COLUMN current_version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE business_document_versions ADD COLUMN execution_id VARCHAR(30) REFERENCES agent_executions(id);
ALTER TABLE business_document_versions ADD COLUMN base_hash VARCHAR(64);
ALTER TABLE business_document_versions ADD COLUMN authorization_hash VARCHAR(64);
ALTER TABLE business_document_versions ADD COLUMN readback_status VARCHAR(20) NOT NULL DEFAULT 'pending'
 CHECK (readback_status IN ('pending','verified','needs_review'));
ALTER TABLE business_document_versions ADD COLUMN change_summary TEXT;
UPDATE business_document_versions v SET execution_id=d.execution_id,readback_status='verified'
 FROM business_documents d WHERE v.document_id=d.id AND v.version=1;
CREATE UNIQUE INDEX idx_business_document_version_execution ON business_document_versions(execution_id);

ALTER TABLE feishu_task_exports DROP CONSTRAINT feishu_task_exports_document_id_key;
ALTER TABLE feishu_task_exports ADD COLUMN document_version INTEGER;
ALTER TABLE feishu_task_exports ADD COLUMN document_hash VARCHAR(64);
UPDATE feishu_task_exports f SET document_version=1,document_hash=v.content_hash
 FROM business_document_versions v WHERE f.document_id=v.document_id AND v.version=1;
CREATE UNIQUE INDEX idx_feishu_export_document_version ON feishu_task_exports(document_id,document_version)
 WHERE document_id IS NOT NULL;

ALTER TABLE agent_task_intakes ADD COLUMN prior_proposal JSONB;
ALTER TABLE agent_task_intakes ADD COLUMN revision_note TEXT;
