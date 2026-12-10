-- Run only against the throwaway export database, never the working database.
-- The selected IDs are the three accepted report cases (Apple, Amazon, Nantong).
BEGIN;
DO $$ BEGIN
  IF current_database() <> 's2a_portable_export_20261210' THEN
    RAISE EXCEPTION 'Refusing to prune database %', current_database();
  END IF;
END $$;
SET LOCAL session_replication_role = replica;

CREATE TEMP TABLE keep_reports AS SELECT id,investigation_id,event_id,signal_id FROM reports
 WHERE id IN ('rep_01M9D85EYB42G3R8Y45RBB4BSF','rep_01M9D8A1ZQAKC56HSK0JBS3T2R','rep_01M9B3R5A2Q9EZHHRPYRFPM0WW');
CREATE TEMP TABLE keep_investigations AS SELECT id,signal_id,source_document_id FROM investigations
 WHERE id IN (SELECT investigation_id FROM keep_reports);
CREATE TEMP TABLE keep_executions AS SELECT execution_id AS id FROM business_documents
 WHERE report_id IN (SELECT id FROM keep_reports);
CREATE TEMP TABLE keep_claims AS SELECT id FROM claims WHERE report_id IN (SELECT id FROM keep_reports);
CREATE TEMP TABLE keep_evidences AS SELECT id,doc_id,snapshot_key FROM evidences
 WHERE investigation_id IN (SELECT id FROM keep_investigations);
CREATE TEMP TABLE keep_signals AS SELECT id,document_id,org_id FROM signals
 WHERE id IN (SELECT signal_id FROM keep_investigations UNION SELECT signal_id FROM keep_reports);
CREATE TEMP TABLE keep_documents AS SELECT id,source_id,org_id,snapshot_key FROM documents
 WHERE id IN (SELECT source_document_id FROM keep_investigations UNION SELECT doc_id FROM keep_evidences UNION SELECT document_id FROM keep_signals);
CREATE TEMP TABLE keep_events AS SELECT id FROM events WHERE id IN (SELECT event_id FROM keep_reports);
CREATE TEMP TABLE keep_entities AS SELECT DISTINCT e.id,e.ref_org_id FROM entities e
 JOIN event_entities ee ON ee.entity_id=e.id WHERE ee.event_id IN (SELECT id FROM keep_events);
CREATE TEMP TABLE keep_orgs AS SELECT id FROM organizations WHERE id IN
 (SELECT org_id FROM keep_documents UNION SELECT org_id FROM keep_signals UNION SELECT ref_org_id FROM keep_entities);
CREATE TEMP TABLE keep_sources AS SELECT id FROM sources WHERE id IN (SELECT source_id FROM keep_documents);

DELETE FROM action_suggestions WHERE report_id NOT IN (SELECT id FROM keep_reports);
DELETE FROM agent_plan_events WHERE execution_id NOT IN (SELECT id FROM keep_executions);
DELETE FROM agent_plan_versions WHERE execution_id NOT IN (SELECT id FROM keep_executions);
DELETE FROM agent_task_messages WHERE execution_id NOT IN (SELECT id FROM keep_executions);
DELETE FROM agent_plans WHERE execution_id NOT IN (SELECT id FROM keep_executions);
DELETE FROM execution_events WHERE execution_id NOT IN (SELECT id FROM keep_executions);
DELETE FROM execution_artifacts WHERE execution_id NOT IN (SELECT id FROM keep_executions);
DELETE FROM business_document_versions WHERE document_id NOT IN
 (SELECT id FROM business_documents WHERE execution_id IN (SELECT id FROM keep_executions));
DELETE FROM business_documents WHERE execution_id NOT IN (SELECT id FROM keep_executions);
DELETE FROM agent_executions WHERE id NOT IN (SELECT id FROM keep_executions);
DELETE FROM media_review_jobs;
DELETE FROM media_reviews WHERE report_id NOT IN (SELECT id FROM keep_reports);
DELETE FROM work_item_responses;
DELETE FROM work_items;
DELETE FROM feedback_events;
DELETE FROM global_events;
DELETE FROM process_heartbeats;
DELETE FROM execution_workers;
DELETE FROM backtest_runs;
DELETE FROM ingest_errors;
DELETE FROM investigation_steps WHERE investigation_id NOT IN (SELECT id FROM keep_investigations);
DELETE FROM questions WHERE investigation_id NOT IN (SELECT id FROM keep_investigations);
DELETE FROM evidence_links WHERE claim_id NOT IN (SELECT id FROM keep_claims)
 OR evidence_id NOT IN (SELECT id FROM keep_evidences);
DELETE FROM trust_checks WHERE report_id NOT IN (SELECT id FROM keep_reports);
DELETE FROM trust_claims WHERE report_id NOT IN (SELECT id FROM keep_reports);
DELETE FROM trust_evidences WHERE investigation_id NOT IN (SELECT id FROM keep_investigations);
DELETE FROM claims WHERE id NOT IN (SELECT id FROM keep_claims);
DELETE FROM evidences WHERE id NOT IN (SELECT id FROM keep_evidences);
DELETE FROM event_relations WHERE source_id NOT IN (SELECT id FROM keep_events UNION SELECT id FROM keep_entities)
 OR target_id NOT IN (SELECT id FROM keep_events UNION SELECT id FROM keep_entities)
 OR (evidence_id IS NOT NULL AND evidence_id NOT IN (SELECT id FROM keep_evidences));
DELETE FROM event_entities WHERE event_id NOT IN (SELECT id FROM keep_events)
 OR entity_id NOT IN (SELECT id FROM keep_entities);
DELETE FROM entities WHERE id NOT IN (SELECT id FROM keep_entities);
DELETE FROM events WHERE id NOT IN (SELECT id FROM keep_events);
DELETE FROM reports WHERE id NOT IN (SELECT id FROM keep_reports);
DELETE FROM investigations WHERE id NOT IN (SELECT id FROM keep_investigations);
DELETE FROM signals WHERE id NOT IN (SELECT id FROM keep_signals);
DELETE FROM documents WHERE id NOT IN (SELECT id FROM keep_documents);
DELETE FROM org_stats WHERE org_id NOT IN (SELECT id FROM keep_orgs);
DELETE FROM organizations WHERE id NOT IN (SELECT id FROM keep_orgs);
DELETE FROM sources WHERE id NOT IN (SELECT id FROM keep_sources);
-- The archive contains saved source documents, not a live crawling schedule.
UPDATE sources SET enabled=false,config='{}'::jsonb,last_run_status=NULL;
SET LOCAL session_replication_role = origin;
COMMIT;

SELECT 'reports' AS kind,count(*) FROM reports
 UNION ALL SELECT 'investigations',count(*) FROM investigations
 UNION ALL SELECT 'business_documents',count(*) FROM business_documents
 UNION ALL SELECT 'media_reviews',count(*) FROM media_reviews
 UNION ALL SELECT 'evidences',count(*) FROM evidences;
