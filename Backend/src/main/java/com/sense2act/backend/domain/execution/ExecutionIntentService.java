package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import com.sense2act.backend.domain.report.ReportService;
import com.sense2act.backend.domain.investigation.InvestigationService;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.beans.factory.annotation.Value;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** Persistent intake only: never interpret receipt of an intent as execution success. */
@Service
public class ExecutionIntentService {
    @Value("${SENSE2ACT_RUN_MODE:cloud}") private String runMode="cloud";
    public record WorkItemGrant(String title, String body, String completion_criteria,
                                String assignee_id, List<String> evidence_ids) {}
    public record InvestigateThenAct(String subject, String question, String domain, String document_id,
                                     String instruction, String idempotency_key) {}
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final ReportService reports;
    private final InvestigationService investigations;
    private final TrustAssessmentService trust;
    @org.springframework.beans.factory.annotation.Autowired
    private PlanExecutionGuard planningGuard;
    public ExecutionIntentService(JdbcTemplate db, ObjectMapper json, ReportService reports,
                                  InvestigationService investigations, TrustAssessmentService trust) {
        this.db = db; this.json = json; this.reports = reports; this.investigations = investigations;
        this.trust = trust;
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
        var verified = trust.assess(reportId, intendedUse, "internal_follow_up", Map.of());
        @SuppressWarnings("unchecked")
        var assessments = (Map<String,Object>) verified.get("claims");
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
            @SuppressWarnings("unchecked")
            var trusted = (Map<String,Object>) assessments.get(claim.id());
            if (trusted != null) {
                item.put("assessment", trusted.get("assessment"));
                item.put("uncertainty", trusted.get("uncertainty"));
                item.put("usage_policy", trusted.get("usage_policy"));
            }
            claims.add(item);
        }
        @SuppressWarnings("unchecked")
        var taskClaims = (List<Map<String,Object>>) verified.get("claim_rows");
        for (var taskClaim : taskClaims) {
            if (!"task_verification".equals(taskClaim.get("origin"))) continue;
            String claimId = taskClaim.get("id").toString();
            @SuppressWarnings("unchecked")
            var trusted = (Map<String,Object>) assessments.get(claimId);
            var item = new TreeMap<String,Object>();
            item.put("id", claimId); item.put("source_claim_id", claimId);
            item.put("text", taskClaim.get("text")); item.put("status", "task_verification");
            item.put("evidence_ids", List.of());
            item.put("assessment", trusted.get("assessment"));
            item.put("uncertainty", trusted.get("uncertainty"));
            item.put("usage_policy", trusted.get("usage_policy"));
            claims.add(item);
        }
        var result = new TreeMap<String,Object>();
        result.put("schema_version", "execution_context.v1"); result.put("report_id", report.id());
        result.put("investigation_id", report.investigationId()); result.put("intended_use", intendedUse);
        result.put("claims", claims); result.put("pending_findings", report.pendingFindings());
        result.put("action_suggestions", report.actionSuggestions());
        result.put("evidences", verified.get("evidences"));
        result.put("task_trust_assessments", trust.available(reportId));
        result.put("media_reference_reviews", db.queryForList("SELECT id,title,result,created_at FROM media_reviews WHERE report_id=? ORDER BY created_at DESC LIMIT 10",reportId).stream().map(row -> {
            var media=new LinkedHashMap<String,Object>();
            media.put("id",row.get("id")); media.put("title",row.get("title"));
            try { var data=json.readTree(row.get("result").toString());
                ((com.fasterxml.jackson.databind.node.ObjectNode)data).remove(List.of("previews","sample_preview"));
                media.put("result",data);
            } catch(Exception e) { media.put("decision","unknown"); }
            return media;
        }).toList());
        result.put("action_type", "internal_follow_up"); result.put("scope", Map.of());
        result.put("decision", verified.get("decision"));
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
            encode(Map.of("requested_by", user, "allowed_actions", List.of(), "reason", "等待用户指定事项内容并授权")),
            "任务已保存；请指定核查事项内容并授权，尚未执行网页操作");
        if (inserted == 1) {
            db.update("INSERT INTO execution_events(execution_id,seq,phase,summary) VALUES (?,1,'authorization_pending',?)", id, "指令和证据版本已保存；等待用户明确授权");
            db.update("INSERT INTO agent_conversations(root_execution_id,owner_id,report_id) VALUES (?,?,?)",id,user,reportId);
            db.update("INSERT INTO agent_conversation_messages(root_execution_id,execution_id,role,content) VALUES (?,?,'user',?)",id,id,instruction);
        }
        var row = db.queryForMap("SELECT id,request_hash FROM agent_executions WHERE requested_by=? AND idempotency_key=?", user, key);
        if (!fingerprint.equals(row.get("request_hash"))) throw BusinessException.conflict("同一幂等键对应的指令不同");
        return detail(user, row.get("id").toString());
    }
    @Transactional
    public Map<String,Object> createAfterInvestigation(String user, InvestigateThenAct request) {
        if (request == null || request.instruction() == null || request.instruction().isBlank()
                || request.instruction().length() > 8000 || request.idempotency_key() == null
                || !request.idempotency_key().matches("[A-Za-z0-9_-]{8,100}"))
            throw BusinessException.badRequest("需要调查后指令及 8–100 位幂等键");
        String fingerprint = hash(encode(Arrays.asList(request.subject(), request.question(), request.document_id(),
                request.instruction(), request.domain() == null ? "" : request.domain())));
        var existing = db.queryForList("SELECT id,request_hash FROM agent_executions WHERE requested_by=? AND idempotency_key=?", user, request.idempotency_key());
        if (!existing.isEmpty()) {
            if (!fingerprint.equals(existing.getFirst().get("request_hash"))) throw BusinessException.conflict("同一幂等键对应不同指令");
            return detail(user, existing.getFirst().get("id").toString());
        }
        var investigation = investigations.createUserRequest(user, new InvestigationService.UserRequest(
                request.subject(), request.question(), request.domain(), request.document_id()));
        String id = IdGen.next("exe");
        db.update("INSERT INTO agent_executions(id,requested_by,report_id,investigation_id,instruction,idempotency_key,request_hash,context_snapshot,authorization_snapshot,status,last_error) VALUES (?,?,NULL,?,?,?,?,?::jsonb,?::jsonb,'waiting_investigation',NULL)",
                id, user, investigation.id(), request.instruction(), request.idempotency_key(), fingerprint,
                encode(Map.of("schema_version", "execution_context.v1", "decision", "unknown", "reason", "waiting_investigation")),
                encode(Map.of("requested_by", user, "allowed_actions", List.of())));
        db.update("INSERT INTO agent_conversations(root_execution_id,owner_id) VALUES (?,?)",id,user);
        db.update("INSERT INTO agent_conversation_messages(root_execution_id,execution_id,role,content) VALUES (?,?,'user',?)",id,id,request.instruction());
        appendEvent(id, "investigation_requested", "用户主动调查已立项；等待报告，不执行网页动作");
        return detail(user, id);
    }
    @Scheduled(fixedDelay = 5000)
    @Transactional
    public void resumeAfterInvestigation() {
        var waiting = db.queryForList("SELECT e.id,e.investigation_id,i.status FROM agent_executions e JOIN investigations i ON i.id=e.investigation_id WHERE e.status='waiting_investigation' AND i.status IN ('completed','failed','stopped') ORDER BY e.created_at LIMIT 20");
        for (var row : waiting) {
            String id = row.get("id").toString();
            String investigationId = row.get("investigation_id").toString();
            if (!"completed".equals(row.get("status"))) {
                if (db.update("UPDATE agent_executions SET status='failed',last_error=?,updated_at=now() WHERE id=? AND status='waiting_investigation'",
                        "关联调查未完成；未执行网页动作", id) == 1)
                    appendEvent(id, "investigation_unavailable", "关联调查未完成；未执行网页动作");
                continue;
            }
            var reportRows = db.queryForList("SELECT id FROM reports WHERE investigation_id=? AND status='published' ORDER BY created_at DESC LIMIT 1", investigationId);
            if (reportRows.isEmpty()) continue;
            String reportId = reportRows.getFirst().get("id").toString();
            var task = db.queryForMap("SELECT instruction FROM agent_executions WHERE id=?", id);
            String contextJson = encode(context(reportId, task.get("instruction").toString()));
            if (db.update("UPDATE agent_executions SET report_id=?,context_snapshot=?::jsonb,status='waiting_user',last_error=NULL,updated_at=now() WHERE id=? AND status='waiting_investigation'",
                    reportId, contextJson, id) == 1) {
                db.update("UPDATE agent_conversations SET report_id=? WHERE root_execution_id=?",reportId,id);
                appendEvent(id, "investigation_completed", "调查报告已形成；等待用户指定并授权网页事项");
            }
        }
    }
    public List<Map<String,Object>> list(String user, String reportId) {
        return db.queryForList("SELECT id,report_id,instruction,status,last_error,created_at FROM agent_executions WHERE requested_by=? AND report_id=? AND root_execution_id IS NULL ORDER BY created_at DESC LIMIT 100", user, reportId);
    }
    public List<Map<String,Object>> listPage(String user,String report,String query,String status,int page) {
        if(page<0 || page>10000 || query.length()>200 || !Set.of("all","succeeded","waiting_user").contains(status))
            throw BusinessException.badRequest("任务筛选条件不正确");
        return db.queryForList("SELECT id,report_id,instruction,status,last_error,created_at FROM agent_executions WHERE requested_by=? AND report_id=? AND root_execution_id IS NULL AND (?='all' OR status=?) AND position(lower(?) in lower(instruction))>0 ORDER BY updated_at DESC,id LIMIT 20 OFFSET ?",user,report,status,status,query,page*20);
    }
    public List<Map<String,Object>> listByInvestigation(String user, String investigationId) {
        return db.queryForList("SELECT id,report_id,investigation_id,instruction,status,last_error,created_at FROM agent_executions WHERE requested_by=? AND investigation_id=? AND root_execution_id IS NULL ORDER BY created_at DESC LIMIT 100", user, investigationId);
    }
    public Map<String,Object> detail(String user, String id) {
        var rows = db.queryForList("SELECT id,report_id,investigation_id,instruction,status,outcome,last_error,execution_environment,root_execution_id,parent_document_id,base_document_version,context_snapshot::text AS context_json,authorization_snapshot::text AS authorization_json,created_at FROM agent_executions WHERE requested_by=? AND id=?", user, id);
        if (rows.isEmpty()) throw BusinessException.notFound("执行任务不存在");
        return rows.getFirst();
    }
    public List<Map<String,Object>> artifacts(String user, String id) {
        detail(user, id);
        return db.queryForList("SELECT id,artifact_type,target_system,business_record_id,document_id,display_name,verification::text AS verification_json,created_at FROM execution_artifacts WHERE execution_id=? ORDER BY created_at", id);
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
        var rows = db.queryForList("SELECT report_id,status,context_snapshot::text AS context_json FROM agent_executions WHERE id=? AND requested_by=? FOR UPDATE", id, user);
        if (rows.isEmpty()) throw BusinessException.notFound("执行任务不存在");
        if (!"waiting_user".equals(rows.getFirst().get("status"))) throw BusinessException.conflict("任务不在等待授权状态");
        boolean planned = planningGuard != null && planningGuard.assertGrant(id, grant);
        try {
            if (!planned && "condition_not_met".equals(json.readTree(rows.getFirst().get("context_json").toString())
                    .path("decision").asText()))
                throw BusinessException.conflict("任务相关核验反驳了动作前提，不得授权执行");
        } catch (com.fasterxml.jackson.core.JsonProcessingException e) {
            throw new IllegalStateException("Invalid execution context", e);
        }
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
    public List<Map<String,Object>> queued(int limit, String requestedBy) {
        int safeLimit = Math.max(1, Math.min(limit, 20));
        if (requestedBy != null) {
            if (!requestedBy.matches("usr_[A-Za-z0-9]{20,30}"))
                throw BusinessException.badRequest("执行队列需要有效的用户编号");
            return db.queryForList("SELECT id,requested_by,report_id FROM agent_executions WHERE status='queued' AND requested_by=? ORDER BY created_at,id LIMIT ?", requestedBy, safeLimit);
        }
        return db.queryForList("SELECT id,requested_by,report_id,instruction,context_snapshot::text AS context_json,authorization_snapshot::text AS authorization_json FROM agent_executions WHERE status='queued' ORDER BY created_at LIMIT ?", safeLimit);
    }
    @Transactional(noRollbackFor = BusinessException.class)
    public Map<String,Object> startInternal(String id) {
        return startAuthorized(id,false);
    }
    @Transactional(noRollbackFor = BusinessException.class)
    public Map<String,Object> startLocalDocumentInternal(String id) {
        if(!"interactive".equals(runMode))throw BusinessException.conflict("本机文档执行服务未启用");
        return startAuthorized(id,true);
    }
    private Map<String,Object> startAuthorized(String id,boolean localDocument) {
        var locked = db.queryForList("SELECT status FROM agent_executions WHERE id=? FOR UPDATE", id);
        if (locked.isEmpty() || !"queued".equals(locked.getFirst().get("status")))
            throw BusinessException.conflict("任务已被领取或不在队列中");
        if(localDocument && !Boolean.TRUE.equals(db.queryForObject("SELECT authorization_snapshot->>'action'='create_business_document' FROM agent_executions WHERE id=?",Boolean.class,id)))
            throw BusinessException.conflict("本机执行器只处理说明文档授权");
        if (planningGuard != null) planningGuard.assertStart(id);
        int changed = db.update("UPDATE agent_executions SET status='running',updated_at=now() WHERE id=? AND status='queued'", id);
        if (changed != 1) throw BusinessException.conflict("任务已被领取或不在队列中");
        appendEvent(id, localDocument?"local_document_started":"browser_started", localDocument?"本机文档执行器已领取授权任务，尚未生成产物":"云浏览器执行器已领取任务，尚未生成产物");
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
