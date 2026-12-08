package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import com.sense2act.backend.domain.report.ReportService;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** Persistent intake only: never interpret receipt of an intent as execution success. */
@Service
public class ExecutionIntentService {
    public record WorkItemGrant(String title, String body, String completion_criteria,
                                String assignee_id, List<String> evidence_ids) {}
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final ReportService reports;
    public ExecutionIntentService(JdbcTemplate db, ObjectMapper json, ReportService reports) {
        this.db = db; this.json = json; this.reports = reports;
    }
    private String encode(Object value) {
        try { return json.writeValueAsString(value); }
        catch (Exception e) { throw new IllegalStateException("Cannot serialize execution", e); }
    }
    private String hash(String value) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8))); }
        catch (Exception e) { throw new IllegalStateException(e); }
    }
    public Map<String,Object> context(String reportId, String intendedUse) {
        var report = reports.detail(reportId);
        var claims = new ArrayList<Map<String,Object>>();
        for (var claim : report.claims()) {
            var dimensions = new TreeMap<String,Object>();
            for (var d : List.of("content_authenticity", "factual_accuracy", "context_consistency", "source_reliability", "evidence_sufficiency"))
                dimensions.put(d, Map.of("status", "not_checked", "reason", "该报告尚无任务相关五维检查记录", "evidence_ids", List.of(), "check_ids", List.of()));
            var item = new TreeMap<String,Object>();
            item.put("id", claim.id()); item.put("source_claim_id", claim.sourceClaimId());
            item.put("text", claim.text()); item.put("status", claim.status());
            item.put("evidence_ids", claim.evidences().stream().map(ReportService.EvidenceRef::id).toList());
            var assessment = new TreeMap<String,Object>();
            assessment.put("dimensions", dimensions); assessment.put("checked_at", null); assessment.put("scope", Map.of());
            item.put("assessment", assessment);
            item.put("uncertainty", List.of("尚未针对本次任务检查证据；旧结论不自动满足动作前提"));
            item.put("usage_policy", Map.of("decision", "unknown", "requires_authorization", true));
            claims.add(item);
        }
        var result = new TreeMap<String,Object>();
        result.put("schema_version", "execution_context.v1"); result.put("report_id", report.id());
        result.put("investigation_id", report.investigationId()); result.put("intended_use", intendedUse);
        result.put("claims", claims); result.put("pending_findings", report.pendingFindings());
        result.put("action_suggestions", report.actionSuggestions()); result.put("decision", "unknown");
        result.put("context_version", hash(encode(result)));
        return result;
    }
    @Transactional
    public Map<String,Object> create(String user, String reportId, String instruction, String key) {
        if (instruction == null || instruction.isBlank() || instruction.length() > 8000 ||
            key == null || !key.matches("[A-Za-z0-9_-]{8,100}") || reportId == null)
            throw BusinessException.badRequest("需要报告、1–8000 字指令及 8–100 位幂等键");
        var fingerprint = hash(encode(List.of(reportId, instruction)));
        var context = context(reportId, instruction);
        var id = IdGen.next("exe");
        int inserted = db.update("INSERT INTO agent_executions(id,requested_by,report_id,instruction,idempotency_key,request_hash,context_snapshot,authorization_snapshot,status,last_error) VALUES (?,?,?,?,?,?,?::jsonb,?::jsonb,'waiting_user',?) ON CONFLICT(requested_by,idempotency_key) DO NOTHING",
            id, user, reportId, instruction, key, fingerprint, encode(context),
            encode(Map.of("requested_by", user, "allowed_actions", List.of(), "reason", "云端执行接入未验收，尚未授予工具动作")),
            "AgentArts 云端执行尚未接通；任务已保存，尚未执行网页操作");
        if (inserted == 1) db.update("INSERT INTO execution_events(execution_id,seq,phase,summary) VALUES (?,1,'integration_pending',?)", id, "指令和证据版本已保存；等待云端接入验收");
        var row = db.queryForMap("SELECT id,request_hash FROM agent_executions WHERE requested_by=? AND idempotency_key=?", user, key);
        if (!fingerprint.equals(row.get("request_hash"))) throw BusinessException.conflict("同一幂等键对应的指令不同");
        return detail(user, row.get("id").toString());
    }
    public List<Map<String,Object>> list(String user, String reportId) {
        return db.queryForList("SELECT id,report_id,instruction,status,last_error,created_at FROM agent_executions WHERE requested_by=? AND report_id=? ORDER BY created_at DESC LIMIT 100", user, reportId);
    }
    public Map<String,Object> detail(String user, String id) {
        var rows = db.queryForList("SELECT id,report_id,instruction,status,outcome,last_error,execution_environment,context_snapshot::text AS context_json,authorization_snapshot::text AS authorization_json,created_at FROM agent_executions WHERE requested_by=? AND id=?", user, id);
        if (rows.isEmpty()) throw BusinessException.notFound("执行任务不存在");
        return rows.getFirst();
    }
    public List<Map<String,Object>> artifacts(String user, String id) {
        detail(user, id);
        return db.queryForList("SELECT id,artifact_type,target_system,business_record_id,display_name,verification::text AS verification_json,created_at FROM execution_artifacts WHERE execution_id=? ORDER BY created_at", id);
    }
    private void appendEvent(String id, String phase, String summary) {
        db.update("INSERT INTO execution_events(execution_id,seq,phase,summary) SELECT ?,COALESCE(MAX(seq),0)+1,?,? FROM execution_events WHERE execution_id=?", id, phase, summary, id);
    }
    @Transactional
    public Map<String,Object> authorizeWorkItem(String user, String id, WorkItemGrant grant) {
        if (grant == null || grant.title() == null || grant.title().isBlank() || grant.title().length() > 200
                || grant.body() == null || grant.body().isBlank() || grant.body().length() > 16000
                || grant.completion_criteria() == null || grant.completion_criteria().isBlank()
                || grant.completion_criteria().length() > 4000 || grant.assignee_id() == null)
            throw BusinessException.badRequest("核查事项需要标题、正文、完成条件和负责人");
        var rows = db.queryForList("SELECT report_id,status FROM agent_executions WHERE id=? AND requested_by=? FOR UPDATE", id, user);
        if (rows.isEmpty()) throw BusinessException.notFound("执行任务不存在");
        if (!"waiting_user".equals(rows.getFirst().get("status"))) throw BusinessException.conflict("任务不在等待授权状态");
        String reportId = rows.getFirst().get("report_id").toString();
        String investigationId = reports.detail(reportId).investigationId();
        if (!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM users WHERE id=? AND role IN ('admin','analyst'))", Boolean.class, grant.assignee_id())))
            throw BusinessException.badRequest("负责人不存在");
        var refs = grant.evidence_ids() == null ? List.<String>of() : grant.evidence_ids();
        if (refs.size() > 30 || refs.stream().anyMatch(ref -> ref == null || ref.isBlank()) || refs.stream().distinct().count() != refs.size())
            throw BusinessException.badRequest("证据引用无效或重复");
        for (String ref : refs) if (!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM evidences WHERE id=? AND investigation_id=?)", Boolean.class, ref, investigationId)))
            throw BusinessException.badRequest("证据不属于关联调查");
        var authorization = new TreeMap<String,Object>();
        authorization.put("action", "create_follow_up_work_item");
        authorization.put("requested_by", user);
        authorization.put("title", grant.title().trim());
        authorization.put("body", grant.body().trim());
        authorization.put("completion_criteria", grant.completion_criteria().trim());
        authorization.put("assignee_id", grant.assignee_id());
        authorization.put("report_id", reportId);
        authorization.put("investigation_id", investigationId);
        authorization.put("evidence_ids", refs);
        db.update("UPDATE agent_executions SET authorization_snapshot=?::jsonb,status='queued',last_error=NULL,updated_at=now() WHERE id=? AND requested_by=? AND status='waiting_user'", encode(authorization), id, user);
        appendEvent(id, "authorized", "用户授权创建一条内部后续核查事项；标题、正文、负责人和证据引用已锁定");
        return detail(user,id);
    }
    public List<Map<String,Object>> queued(int limit) {
        int safeLimit = Math.max(1, Math.min(limit, 20));
        return db.queryForList("SELECT id,requested_by,report_id,instruction,context_snapshot::text AS context_json,authorization_snapshot::text AS authorization_json FROM agent_executions WHERE status='queued' ORDER BY created_at LIMIT ?", safeLimit);
    }
    @Transactional
    public Map<String,Object> startInternal(String id) {
        int changed = db.update("UPDATE agent_executions SET status='running',updated_at=now() WHERE id=? AND status='queued'", id);
        if (changed != 1) throw BusinessException.conflict("任务已被领取或不在队列中");
        appendEvent(id, "browser_started", "云浏览器执行器已领取任务，尚未生成产物");
        return db.queryForMap("SELECT id,requested_by,report_id,instruction,status,context_snapshot::text AS context_json,authorization_snapshot::text AS authorization_json FROM agent_executions WHERE id=?", id);
    }
    public List<Map<String,Object>> workItemsInternal(String id) {
        return db.queryForList("SELECT id,title,status,created_at FROM work_items WHERE execution_id=? ORDER BY created_at", id);
    }
    @Transactional
    public Map<String,Object> deferInternal(String id, String reason) {
        String message = reason == null || reason.isBlank() ? "执行结果未确认，请人工核查" : reason.trim();
        if (message.length() > 200) message = message.substring(0, 200);
        int changed = db.update("UPDATE agent_executions SET status='waiting_user',last_error=?,updated_at=now() WHERE id=? AND status='running'", message, id);
        if (changed != 1) throw BusinessException.conflict("任务当前不能转入人工核查");
        appendEvent(id, "needs_review", message);
        return db.queryForMap("SELECT id,status,last_error FROM agent_executions WHERE id=?", id);
    }
    @Transactional
    public Map<String,Object> verifyWorkItemInternal(String id, String workItemId,
                                                       String runtimeExecutionId, String runtimeVersion) {
        if (workItemId == null || workItemId.isBlank() || runtimeExecutionId == null || runtimeExecutionId.isBlank()
                || runtimeExecutionId.length() > 128 || runtimeVersion == null || runtimeVersion.isBlank()
                || runtimeVersion.length() > 100)
            throw BusinessException.badRequest("需要事项编号、AgentArts 执行编号和已发布版本");
        var tasks = db.queryForList("SELECT requested_by,report_id,status,authorization_snapshot::text AS authorization_json FROM agent_executions WHERE id=? FOR UPDATE", id);
        if (tasks.isEmpty()) throw BusinessException.notFound("执行任务不存在");
        var task = tasks.getFirst();
        if ("succeeded".equals(task.get("status"))) {
            var existing = db.queryForList("SELECT business_record_id FROM execution_artifacts WHERE execution_id=?", id);
            if (!existing.isEmpty() && workItemId.equals(existing.getFirst().get("business_record_id")))
                return db.queryForMap("SELECT id,status,outcome FROM agent_executions WHERE id=?", id);
        }
        if (!"running".equals(task.get("status")) && !"verifying".equals(task.get("status")))
            throw BusinessException.conflict("任务当前不能登记成功产物");
        JsonNode grant;
        try { grant = json.readTree(task.get("authorization_json").toString()); }
        catch (Exception e) { throw new IllegalStateException("Invalid saved authorization", e); }
        if (!"create_follow_up_work_item".equals(grant.path("action").asText()))
            throw BusinessException.conflict("任务未授权创建核查事项");
        var records = db.queryForList("SELECT id,title,body,completion_criteria,assignee_id,investigation_id,report_id,evidence_ids::text AS evidence_json,status FROM work_items WHERE id=? AND execution_id=? AND created_by=?", workItemId, id, task.get("requested_by"));
        if (records.isEmpty()) throw BusinessException.conflict("未回读到归属本任务的业务事项");
        var item = records.getFirst();
        JsonNode actualEvidence;
        try { actualEvidence = json.readTree(item.get("evidence_json").toString()); }
        catch (Exception e) { throw new IllegalStateException("Invalid saved evidence references", e); }
        for (String field : List.of("title", "body", "completion_criteria", "assignee_id", "report_id", "investigation_id"))
            if (!Objects.equals(grant.path(field).asText(), Objects.toString(item.get(field), "")))
                throw BusinessException.conflict("保存事项字段与用户授权不一致: " + field);
        if (!grant.path("evidence_ids").equals(actualEvidence))
            throw BusinessException.conflict("保存事项证据引用与用户授权不一致");
        var verification = Map.of("method", "independent_database_readback", "fields_matched", true,
                "runtime_execution_id", runtimeExecutionId, "runtime_version", runtimeVersion,
                "work_item_status", item.get("status"));
        db.update("INSERT INTO execution_artifacts(id,execution_id,artifact_type,target_system,business_record_id,display_name,verification) VALUES (?,?, 'business_record','sense2act_work_items',?,?,?::jsonb) ON CONFLICT(execution_id,business_record_id) DO NOTHING",
            IdGen.next("art"), id, workItemId, item.get("title"), encode(verification));
        db.update("UPDATE agent_executions SET status='succeeded',outcome='artifact_created',last_error=NULL,updated_at=now() WHERE id=? AND status IN ('running','verifying')", id);
        appendEvent(id, "artifact_verified", "已按编号独立回读事项，标题、正文、完成条件、负责人、报告和证据引用均与授权匹配");
        return db.queryForMap("SELECT id,status,outcome FROM agent_executions WHERE id=?", id);
    }
    public List<Map<String,Object>> events(String user, String id) {
        detail(user,id);
        return db.queryForList("SELECT seq,phase,summary,created_at FROM execution_events WHERE execution_id=? ORDER BY seq",id);
    }
    @Transactional
    public Map<String,Object> cancel(String user, String id) {
        detail(user,id);
        int changed = db.update("UPDATE agent_executions SET status='cancelled',updated_at=now() WHERE id=? AND requested_by=? AND status IN ('queued','waiting_user','waiting_investigation')",id,user);
        if(changed == 1) db.update("INSERT INTO execution_events(execution_id,seq,phase,summary) SELECT ?,COALESCE(MAX(seq),0)+1,'cancelled','用户取消，禁止后续调度' FROM execution_events WHERE execution_id=?",id,id);
        return detail(user,id);
    }
}
