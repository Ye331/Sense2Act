-- Task-specific checks are separate from investigation evidence, which is immutable after reporting.
CREATE TABLE trust_evidences (
    id VARCHAR(60) PRIMARY KEY,
    investigation_id VARCHAR(30) NOT NULL REFERENCES investigations(id),
    source_url TEXT NOT NULL,
    source_role VARCHAR(80) NOT NULL,
    lineage_root VARCHAR(200) NOT NULL,
    locator JSONB NOT NULL,
    excerpt TEXT NOT NULL,
    source_sha256 VARCHAR(64),
    retrieved_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_trust_evidences_investigation ON trust_evidences(investigation_id);

CREATE TABLE trust_checks (
    id VARCHAR(80) PRIMARY KEY,
    report_id VARCHAR(30) NOT NULL REFERENCES reports(id),
    claim_id VARCHAR(30) NOT NULL REFERENCES claims(id),
    dimension VARCHAR(30) NOT NULL CHECK (dimension IN
        ('content_authenticity','factual_accuracy','context_consistency','source_reliability','evidence_sufficiency')),
    status VARCHAR(20) NOT NULL CHECK (status IN ('supported','refuted','inconclusive','not_checked')),
    method VARCHAR(120) NOT NULL,
    reason TEXT NOT NULL,
    evidence_ids JSONB NOT NULL,
    intended_use VARCHAR(200) NOT NULL,
    action_type VARCHAR(60) NOT NULL,
    scope JSONB NOT NULL,
    checked_at TIMESTAMPTZ NOT NULL,
    specialist_validated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_trust_checks_task ON trust_checks(report_id,intended_use,action_type,claim_id);
