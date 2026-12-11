-- A user instruction may need a new investigation before a report exists.
ALTER TABLE agent_executions ALTER COLUMN report_id DROP NOT NULL;
ALTER TABLE agent_executions ADD COLUMN investigation_id VARCHAR(30) REFERENCES investigations(id);
ALTER TABLE agent_executions ADD CONSTRAINT ck_execution_source CHECK (report_id IS NOT NULL OR investigation_id IS NOT NULL);
CREATE INDEX idx_execution_waiting_investigation ON agent_executions(investigation_id, status)
    WHERE status = 'waiting_investigation';
