package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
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
        var rows = db.queryForList("SELECT id,report_id,instruction,status,outcome,last_error,execution_environment,context_snapshot::text AS context_json,created_at FROM agent_executions WHERE requested_by=? AND id=?", user, id);
        if (rows.isEmpty()) throw BusinessException.notFound("执行任务不存在");
        return rows.getFirst();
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
