-- The task verifier may examine a precise claim absent from the original report.
-- Such a claim is clearly marked as reviewer-specified, never silently added to the report.
CREATE TABLE trust_claims (
    id VARCHAR(60) PRIMARY KEY,
    report_id VARCHAR(30) NOT NULL REFERENCES reports(id),
    text TEXT NOT NULL,
    intended_use VARCHAR(200) NOT NULL,
    action_type VARCHAR(60) NOT NULL,
    scope JSONB NOT NULL,
    origin VARCHAR(30) NOT NULL DEFAULT 'task_verification',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_trust_claims_report_task ON trust_claims(report_id,intended_use,action_type);
ALTER TABLE trust_checks ADD COLUMN trust_claim_id VARCHAR(60) REFERENCES trust_claims(id);
ALTER TABLE trust_checks ALTER COLUMN claim_id DROP NOT NULL;
ALTER TABLE trust_checks ADD CONSTRAINT ck_trust_check_one_claim CHECK (
    (claim_id IS NOT NULL AND trust_claim_id IS NULL)
    OR (claim_id IS NULL AND trust_claim_id IS NOT NULL)
);
