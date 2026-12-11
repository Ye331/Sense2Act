package com.sense2act.backend.domain.workitem;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;

@Service
public class WorkItemService {
    private final JdbcTemplate db;
    private final ObjectMapper json;
    @org.springframework.beans.factory.annotation.Autowired
    private com.sense2act.backend.domain.execution.PlanExecutionGuard planningGuard;
    public WorkItemService(JdbcTemplate db, ObjectMapper json) { this.db = db; this.json = json; }

    public record Draft(String title, String body, String assignee_id, String completion_criteria,
                        String investigation_id, String report_id, List<String> evidence_ids,
                        String execution_id, String idempotency_key) {}

    private String encode(Object value) {
        try { return json.writeValueAsString(value); }
        catch (Exception e) { throw new IllegalStateException("Cannot serialize work item", e); }
    }
    private String hash(Object value) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
            .digest(encode(value).getBytes(StandardCharsets.UTF_8))); }
        catch (Exception e) { throw new IllegalStateException(e); }
    }
    private boolean exists(String sql, Object... args) { return Boolean.TRUE.equals(db.queryForObject(sql, Boolean.class, args)); }
    private void validate(Draft draft, String actor) {
        if (draft == null || draft.title() == null || draft.title().isBlank() || draft.title().length() > 200
            || draft.body() == null || draft.body().isBlank() || draft.body().length() > 16000
            || draft.completion_criteria() == null || draft.completion_criteria().isBlank()
            || draft.completion_criteria().length() > 4000 || draft.assignee_id() == null
            || draft.idempotency_key() == null || !draft.idempotency_key().matches("[A-Za-z0-9_-]{8,100}"))
            throw BusinessException.badRequest("标题、正文、负责人、完成条件和有效幂等键均为必填");
        if (!exists("SELECT EXISTS(SELECT 1 FROM users WHERE id=? AND role IN ('admin','analyst'))", draft.assignee_id()))
            throw BusinessException.badRequest("负责人不存在");
        if (draft.investigation_id() != null && !exists("SELECT EXISTS(SELECT 1 FROM investigations WHERE id=?)", draft.investigation_id()))
            throw BusinessException.badRequest("关联调查不存在");
        if (draft.report_id() != null && !exists("SELECT EXISTS(SELECT 1 FROM reports WHERE id=? AND (?::varchar IS NULL OR investigation_id=?))",
            draft.report_id(), draft.investigation_id(), draft.investigation_id()))
            throw BusinessException.badRequest("报告与调查不匹配");
        if (draft.execution_id() != null && (draft.report_id() == null ||
            !exists("SELECT EXISTS(SELECT 1 FROM agent_executions WHERE id=? AND requested_by=? AND report_id=?)",
            draft.execution_id(), actor, draft.report_id())))
            throw BusinessException.badRequest("执行任务不属于当前用户或报告不匹配");
        var refs = draft.evidence_ids() == null ? List.<String>of() : draft.evidence_ids();
        if (refs.size() > 30 || refs.stream().anyMatch(ref -> ref == null || ref.isBlank()) || refs.stream().distinct().count() != refs.size())
            throw BusinessException.badRequest("证据引用无效或重复");
        if (!refs.isEmpty() && draft.investigation_id() == null)
            throw BusinessException.badRequest("引用证据时必须关联调查");
        for (String ref : refs) if (!exists("SELECT EXISTS(SELECT 1 FROM evidences WHERE id=? AND investigation_id=?)", ref, draft.investigation_id()))
            throw BusinessException.badRequest("证据不属于关联调查: " + ref);
        if (draft.execution_id() != null) {
            var tasks = db.queryForList("SELECT status,authorization_snapshot::text AS authorization_json FROM agent_executions WHERE id=? AND requested_by=? FOR UPDATE", draft.execution_id(), actor);
            if (tasks.isEmpty() || !"running".equals(tasks.getFirst().get("status")))
                throw BusinessException.conflict("关联执行任务尚未开始或已停止");
            if (planningGuard != null) planningGuard.assertWrite(draft.execution_id());
            JsonNode grant;
            try { grant = json.readTree(tasks.getFirst().get("authorization_json").toString()); }
            catch (Exception e) { throw new IllegalStateException("Invalid saved work item authorization", e); }
            if (!"create_follow_up_work_item".equals(grant.path("action").asText())
                || !Objects.equals(grant.path("title").asText(), draft.title().trim())
                || !Objects.equals(grant.path("body").asText(), draft.body().trim())
                || !Objects.equals(grant.path("completion_criteria").asText(), draft.completion_criteria().trim())
                || !Objects.equals(grant.path("assignee_id").asText(), draft.assignee_id())
                || !Objects.equals(grant.path("report_id").asText(), draft.report_id())
                || !Objects.equals(grant.path("investigation_id").asText(), draft.investigation_id())
                || !grant.path("evidence_ids").equals(json.valueToTree(refs)))
                throw BusinessException.conflict("事项内容超出本次用户授权");
        }
    }

    @Transactional
    public Map<String,Object> create(String actor, Draft draft) {
        validate(draft, actor);
        var refs = draft.evidence_ids() == null ? List.<String>of() : draft.evidence_ids();
        var fingerprint = hash(List.of(draft.title(), draft.body(), draft.assignee_id(), draft.completion_criteria(),
            draft.investigation_id() == null ? "" : draft.investigation_id(), draft.report_id() == null ? "" : draft.report_id(),
            refs, draft.execution_id() == null ? "" : draft.execution_id()));
        String id = IdGen.next("wki");
        db.update("INSERT INTO work_items(id,created_by,assignee_id,title,body,completion_criteria,investigation_id,report_id,evidence_ids,execution_id,idempotency_key,request_hash) " +
                "VALUES (?,?,?,?,?,?,?,?,?::jsonb,?,?,?) ON CONFLICT(created_by,idempotency_key) DO NOTHING",
            id, actor, draft.assignee_id(), draft.title().trim(), draft.body().trim(), draft.completion_criteria().trim(),
            draft.investigation_id(), draft.report_id(), encode(refs), draft.execution_id(), draft.idempotency_key(), fingerprint);
        var row = db.queryForMap("SELECT id,request_hash FROM work_items WHERE created_by=? AND idempotency_key=?", actor, draft.idempotency_key());
        if (!fingerprint.equals(row.get("request_hash"))) throw BusinessException.conflict("幂等键已用于另一项内容");
        return detail(actor, row.get("id").toString());
    }

    public List<Map<String,Object>> list(String actor) {
        return db.queryForList("SELECT id,title,assignee_id,status,investigation_id,report_id,execution_id,created_at,updated_at " +
            "FROM work_items WHERE created_by=? OR assignee_id=? ORDER BY created_at DESC LIMIT 100", actor, actor);
    }
    public Map<String,Object> detail(String actor, String id) {
        var rows = db.queryForList("SELECT w.id,w.created_by,w.assignee_id,u.name AS assignee_name,w.title,w.body," +
            "w.completion_criteria,w.status,w.investigation_id,w.report_id," +
            "COALESCE(w.investigation_id,r.investigation_id) AS report_investigation_id," +
            "w.evidence_ids::text AS evidence_ids_json,w.execution_id,w.created_at,w.updated_at " +
            "FROM work_items w JOIN users u ON u.id=w.assignee_id LEFT JOIN reports r ON r.id=w.report_id " +
            "WHERE w.id=? AND (w.created_by=? OR w.assignee_id=?)", id, actor, actor);
        if (rows.isEmpty()) throw BusinessException.notFound("业务事项不存在");
        return rows.getFirst();
    }
    public List<Map<String,Object>> responses(String actor, String id) {
        detail(actor, id);
        return db.queryForList("SELECT id,author_id,body,created_at FROM work_item_responses WHERE work_item_id=? ORDER BY created_at,id", id);
    }
    @Transactional
    public Map<String,Object> start(String actor, String id) {
        detail(actor,id);
        int changed = db.update("UPDATE work_items SET status='in_progress',updated_at=now() WHERE id=? AND assignee_id=? AND status='open'", id, actor);
        if (changed != 1) throw BusinessException.conflict("仅负责人可接手待办事项");
        return detail(actor,id);
    }
    @Transactional
    public Map<String,Object> respond(String actor, String id, String body) {
        detail(actor,id);
        if (body == null || body.isBlank() || body.length() > 16000) throw BusinessException.badRequest("答复需要 1–16000 字");
        int changed = db.update("UPDATE work_items SET status='submitted',updated_at=now() WHERE id=? AND assignee_id=? AND status IN ('open','in_progress')", id, actor);
        if (changed != 1) throw BusinessException.conflict("仅负责人可答复未提交事项");
        db.update("INSERT INTO work_item_responses(id,work_item_id,author_id,body) VALUES (?,?,?,?)", IdGen.next("wir"), id, actor, body.trim());
        return detail(actor,id);
    }
    @Transactional
    public Map<String,Object> complete(String actor, String id) {
        detail(actor,id);
        int changed = db.update("UPDATE work_items SET status='completed',updated_at=now() WHERE id=? AND created_by=? AND status='submitted'", id, actor);
        if (changed != 1) throw BusinessException.conflict("仅创建者可验收已提交事项");
        return detail(actor,id);
    }
}
