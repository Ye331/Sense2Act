-- Signal-triggered rows remain unchanged; user requests select a collected source document.
ALTER TABLE investigations ALTER COLUMN signal_id DROP NOT NULL;
ALTER TABLE investigations ADD COLUMN origin VARCHAR(20) NOT NULL DEFAULT 'signal';
ALTER TABLE investigations ADD COLUMN requested_by VARCHAR(30) REFERENCES users(id);
ALTER TABLE investigations ADD COLUMN source_document_id VARCHAR(30) REFERENCES documents(id);
ALTER TABLE investigations ADD COLUMN request_subject VARCHAR(200);
ALTER TABLE investigations ADD COLUMN request_question TEXT;
ALTER TABLE investigations ADD COLUMN request_domain VARCHAR(100);
ALTER TABLE investigations ADD COLUMN request_payload JSONB;
ALTER TABLE investigations ADD COLUMN parent_investigation_id VARCHAR(30) REFERENCES investigations(id);
ALTER TABLE investigations ADD CONSTRAINT ck_investigations_origin CHECK (
    (origin = 'signal' AND signal_id IS NOT NULL AND requested_by IS NULL AND source_document_id IS NULL)
    OR (origin = 'user_request' AND signal_id IS NULL AND requested_by IS NOT NULL
        AND source_document_id IS NOT NULL AND request_subject IS NOT NULL
        AND request_question IS NOT NULL AND request_payload IS NOT NULL)
);
CREATE INDEX idx_investigations_requested_by ON investigations(requested_by, created_at DESC);
