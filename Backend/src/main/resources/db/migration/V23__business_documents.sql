CREATE TABLE business_documents (
 id VARCHAR(30) PRIMARY KEY,
 owner_id VARCHAR(30) NOT NULL REFERENCES users(id),
 execution_id VARCHAR(30) NOT NULL UNIQUE REFERENCES agent_executions(id),
 report_id VARCHAR(30) NOT NULL REFERENCES reports(id),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE business_document_versions (
 document_id VARCHAR(30) NOT NULL REFERENCES business_documents(id),
 version INTEGER NOT NULL,
 content JSONB NOT NULL,
 content_hash VARCHAR(64) NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 PRIMARY KEY(document_id,version)
);
ALTER TABLE execution_artifacts DROP CONSTRAINT execution_artifacts_artifact_type_check;
ALTER TABLE execution_artifacts ALTER COLUMN business_record_id DROP NOT NULL;
ALTER TABLE execution_artifacts ADD COLUMN document_id VARCHAR(30) REFERENCES business_documents(id);
ALTER TABLE execution_artifacts ADD CONSTRAINT artifact_target_type CHECK (
 (artifact_type='business_record' AND business_record_id IS NOT NULL AND document_id IS NULL) OR
 (artifact_type='business_document' AND business_record_id IS NULL AND document_id IS NOT NULL)
);
CREATE UNIQUE INDEX idx_execution_document_artifact ON execution_artifacts(execution_id,document_id) WHERE document_id IS NOT NULL;
