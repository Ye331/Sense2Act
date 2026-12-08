package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.sql.Timestamp;
import java.util.*;

/** Trusted, task-specific observations. Browser/page text never writes this registry. */
@Service
public class TrustAssessmentService {
    public static final List<String> DIMENSIONS = List.of("content_authenticity", "factual_accuracy",
            "context_consistency", "source_reliability", "evidence_sufficiency");
    private static final Set<String> STATUSES = Set.of("supported", "refuted", "inconclusive", "not_checked");
    private final JdbcTemplate db;
    private final ObjectMapper json;

    public TrustAssessmentService(JdbcTemplate db, ObjectMapper json) { this.db = db; this.json = json; }

    public record EvidencePost(String id, String investigation_id, String source_url, String source_role,
                               String lineage_root, Map<String,Object> locator, String excerpt,
                               String source_sha256, OffsetDateTime retrieved_at) {}
    public record ClaimPost(String id, String report_id, String text, String intended_use,
                            String action_type, Map<String,Object> scope) {}
    public record CheckPost(String id, String report_id, String claim_id, String trust_claim_id,
                            String dimension, String status,
                            String method, String reason, List<String> evidence_ids, String intended_use,
                            String action_type, Map<String,Object> scope, OffsetDateTime checked_at,
                            boolean specialist_validated) {}

    private String encode(Object value) {
        try { return json.writeValueAsString(value); }
        catch (Exception e) { throw new IllegalStateException("Cannot encode trust record", e); }
    }
    private JsonNode parse(String value) {
        try { return json.readTree(value); }
        catch (Exception e) { throw new IllegalStateException("Invalid stored trust JSON", e); }
    }
    private static OffsetDateTime readTime(Object value) {
        if (value instanceof OffsetDateTime at) return at;
        if (value instanceof Timestamp at) return at.toInstant().atOffset(ZoneOffset.UTC);
        throw new IllegalStateException("Invalid trust check time");
    }
    private static String stableId(String candidate, String prefix, int max) {
        if (candidate == null || candidate.isBlank()) return IdGen.next(prefix);
        if (candidate.length() > max || !candidate.matches("[A-Za-z0-9_-]{8,80}"))
            throw BusinessException.badRequest("核验编号格式非法");
        return candidate;
    }
    private static String required(String value, int max, String label) {
        if (value == null || value.isBlank() || value.length() > max)
            throw BusinessException.badRequest(label + "缺失或过长");
        return value.strip();
    }
    private void validateLocator(Map<String,Object> locator) {
        if (locator == null || locator.isEmpty()) throw BusinessException.badRequest("需要证据定位");
        String kind = Objects.toString(locator.get("kind"), "");
        if ("video".equals(kind)) {
            Object start = locator.get("start_ms"), end = locator.get("end_ms");
            if (!(start instanceof Number) || !(end instanceof Number)
                    || ((Number) start).longValue() < 0
                    || ((Number) end).longValue() <= ((Number) start).longValue()
                    || required(Objects.toString(locator.get("transcript_text"), null), 5000,
                                "字幕原文").isBlank())
                throw BusinessException.badRequest("视频证据需要有效起止毫秒和字幕原文");
        } else if ("pdf".equals(kind)) {
            if (!(locator.get("page") instanceof Number page) || page.intValue() < 1)
                throw BusinessException.badRequest("PDF 证据需要有效页码");
        } else if ("web".equals(kind)) {
            required(Objects.toString(locator.get("selector"), null), 500, "网页定位");
        } else throw BusinessException.badRequest("证据定位仅支持 video/pdf/web");
    }

    @Transactional
    public Map<String,Object> registerEvidence(EvidencePost post) {
        if (post == null) throw BusinessException.badRequest("缺少证据");
        String id = stableId(post.id(), "tev", 60);
        required(post.investigation_id(), 30, "调查编号");
        required(post.source_url(), 2000, "原始 URL");
        if (!post.source_url().startsWith("https://")) throw BusinessException.badRequest("原始 URL 必须为 HTTPS");
        required(post.source_role(), 80, "来源角色");
        required(post.lineage_root(), 200, "来源谱系根");
        required(post.excerpt(), 8000, "证据摘录");
        if (post.retrieved_at() == null) throw BusinessException.badRequest("需要获取时间");
        validateLocator(post.locator());
        if (post.source_sha256() != null && !post.source_sha256().matches("[a-fA-F0-9]{64}"))
            throw BusinessException.badRequest("源摘要必须为 SHA-256");
        if (!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM investigations WHERE id=?)",
                Boolean.class, post.investigation_id()))) throw BusinessException.notFound("调查不存在");
        int saved = db.update("INSERT INTO trust_evidences(id,investigation_id,source_url,source_role,lineage_root,locator,excerpt,source_sha256,retrieved_at) VALUES (?,?,?,?,?,?::jsonb,?,?,?) " +
                        "ON CONFLICT(id) DO UPDATE SET id=EXCLUDED.id WHERE " +
                        "trust_evidences.investigation_id=EXCLUDED.investigation_id AND trust_evidences.source_url=EXCLUDED.source_url " +
                        "AND trust_evidences.source_role=EXCLUDED.source_role AND trust_evidences.lineage_root=EXCLUDED.lineage_root " +
                        "AND trust_evidences.locator=EXCLUDED.locator AND trust_evidences.excerpt=EXCLUDED.excerpt " +
                        "AND trust_evidences.source_sha256 IS NOT DISTINCT FROM EXCLUDED.source_sha256 " +
                        "AND trust_evidences.retrieved_at=EXCLUDED.retrieved_at",
                id, post.investigation_id(), post.source_url(), post.source_role(), post.lineage_root(),
                encode(post.locator()), post.excerpt(), post.source_sha256(), post.retrieved_at());
        if (saved != 1) throw BusinessException.conflict("证据编号已用于不同内容");
        return Map.of("id", id, "investigation_id", post.investigation_id());
    }

    @Transactional
    public Map<String,Object> registerClaim(ClaimPost post) {
        if (post == null) throw BusinessException.badRequest("缺少待核声明");
        String id = stableId(post.id(), "tcl", 60);
        required(post.text(), 4000, "待核声明");
        required(post.intended_use(), 200, "目标用途");
        required(post.action_type(), 60, "动作类型");
        if (post.scope() == null) throw BusinessException.badRequest("需要适用范围");
        if (!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM reports WHERE id=?)",
                Boolean.class, post.report_id()))) throw BusinessException.notFound("报告不存在");
        int saved = db.update("INSERT INTO trust_claims(id,report_id,text,intended_use,action_type,scope) VALUES (?,?,?,?,?,?::jsonb) " +
                        "ON CONFLICT(id) DO UPDATE SET id=EXCLUDED.id WHERE trust_claims.report_id=EXCLUDED.report_id " +
                        "AND trust_claims.text=EXCLUDED.text AND trust_claims.intended_use=EXCLUDED.intended_use " +
                        "AND trust_claims.action_type=EXCLUDED.action_type AND trust_claims.scope=EXCLUDED.scope",
                id, post.report_id(), post.text().strip(), post.intended_use(), post.action_type(),
                encode(post.scope()));
        if (saved != 1) throw BusinessException.conflict("待核声明编号已用于不同内容");
        return Map.of("id", id, "report_id", post.report_id());
    }

    @Transactional
    public Map<String,Object> registerCheck(CheckPost post) {
        if (post == null) throw BusinessException.badRequest("缺少检查记录");
        String id = stableId(post.id(), "tch", 80);
        if (!DIMENSIONS.contains(post.dimension()) || !STATUSES.contains(post.status()))
            throw BusinessException.badRequest("五维名称或状态非法");
        required(post.method(), 120, "检查方法"); required(post.reason(), 4000, "检查理由");
        required(post.intended_use(), 200, "目标用途"); required(post.action_type(), 60, "动作类型");
        if (post.scope() == null || post.checked_at() == null) throw BusinessException.badRequest("需要适用范围和检查时间");
        if (post.evidence_ids() == null || post.evidence_ids().isEmpty() || post.evidence_ids().size() > 20
                || new HashSet<>(post.evidence_ids()).size() != post.evidence_ids().size())
            throw BusinessException.badRequest("检查必须引用不重复的定位证据");
        boolean reportClaim = post.claim_id() != null && !post.claim_id().isBlank();
        boolean trustClaim = post.trust_claim_id() != null && !post.trust_claim_id().isBlank();
        if (reportClaim == trustClaim) throw BusinessException.badRequest("检查必须且只能引用一条报告或任务待核声明");
        var claims = reportClaim
                ? db.queryForList("SELECT r.investigation_id FROM claims c JOIN reports r ON r.id=c.report_id WHERE c.id=? AND r.id=?",
                    post.claim_id(), post.report_id())
                : db.queryForList("SELECT r.investigation_id FROM trust_claims c JOIN reports r ON r.id=c.report_id WHERE c.id=? AND r.id=? AND c.intended_use=? AND c.action_type=? AND c.scope=?::jsonb",
                    post.trust_claim_id(), post.report_id(), post.intended_use(), post.action_type(), encode(post.scope()));
        if (claims.isEmpty()) throw BusinessException.badRequest("声明不属于报告");
        String investigationId = claims.getFirst().get("investigation_id").toString();
        for (String evidenceId : post.evidence_ids())
            if (!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM trust_evidences WHERE id=? AND investigation_id=?)",
                    Boolean.class, evidenceId, investigationId)))
                throw BusinessException.badRequest("检查引用的证据不属于调查");
        if ("content_authenticity".equals(post.dimension()) && post.specialist_validated())
            throw BusinessException.badRequest("专业内容鉴伪尚未接通，不能标为已验证");
        int saved = db.update("INSERT INTO trust_checks(id,report_id,claim_id,trust_claim_id,dimension,status,method,reason,evidence_ids,intended_use,action_type,scope,checked_at,specialist_validated) VALUES (?,?,?,?,?,?,?,?,?::jsonb,?,?,?::jsonb,?,?) " +
                        "ON CONFLICT(id) DO UPDATE SET id=EXCLUDED.id WHERE trust_checks.report_id=EXCLUDED.report_id " +
                        "AND trust_checks.claim_id IS NOT DISTINCT FROM EXCLUDED.claim_id " +
                        "AND trust_checks.trust_claim_id IS NOT DISTINCT FROM EXCLUDED.trust_claim_id " +
                        "AND trust_checks.dimension=EXCLUDED.dimension AND trust_checks.status=EXCLUDED.status " +
                        "AND trust_checks.method=EXCLUDED.method AND trust_checks.reason=EXCLUDED.reason " +
                        "AND trust_checks.evidence_ids=EXCLUDED.evidence_ids AND trust_checks.intended_use=EXCLUDED.intended_use " +
                        "AND trust_checks.action_type=EXCLUDED.action_type AND trust_checks.scope=EXCLUDED.scope " +
                        "AND trust_checks.checked_at=EXCLUDED.checked_at " +
                        "AND trust_checks.specialist_validated=EXCLUDED.specialist_validated",
                id, post.report_id(), reportClaim ? post.claim_id() : null,
                trustClaim ? post.trust_claim_id() : null,
                post.dimension(), post.status(), post.method(),
                post.reason(), encode(post.evidence_ids()), post.intended_use(), post.action_type(),
                encode(post.scope()), post.checked_at(), post.specialist_validated());
        if (saved != 1) throw BusinessException.conflict("检查编号已用于不同内容");
        return Map.of("id", id, "report_id", post.report_id());
    }

    @Transactional(readOnly = true)
    public List<Map<String,Object>> checks(String reportId) {
        return db.queryForList("SELECT c.id,COALESCE(c.claim_id,c.trust_claim_id) AS claim_id,c.trust_claim_id,c.dimension,c.status,c.reason,c.method,c.evidence_ids::text AS evidence_json,c.intended_use,c.action_type,c.scope::text AS scope_json,c.checked_at,c.specialist_validated FROM trust_checks c WHERE c.report_id=? ORDER BY c.checked_at,c.id", reportId);
    }

    @Transactional(readOnly = true)
    public List<Map<String,Object>> claims(String reportId) {
        return db.queryForList("SELECT id,text,intended_use,action_type,scope::text AS scope_json,origin FROM trust_claims WHERE report_id=? ORDER BY created_at,id", reportId);
    }

    /** Explicitly scoped assessments for an Agent's read-only planning context. */
    @Transactional(readOnly = true)
    public List<Map<String,Object>> available(String reportId) {
        var entries = new ArrayList<Map<String,Object>>();
        for (var claim : claims(reportId)) {
            @SuppressWarnings("unchecked")
            Map<String,Object> scope = json.convertValue(parse(claim.get("scope_json").toString()), Map.class);
            String use = claim.get("intended_use").toString();
            String action = claim.get("action_type").toString();
            var assessed = assess(reportId, use, action, scope);
            @SuppressWarnings("unchecked")
            var byClaim = (Map<String,Object>) assessed.get("claims");
            var entry = new LinkedHashMap<String,Object>();
            entry.put("id", claim.get("id")); entry.put("text", claim.get("text"));
            entry.put("intended_use", use); entry.put("action_type", action);
            entry.put("scope", scope); entry.put("assessment", byClaim.get(claim.get("id")));
            entry.put("evidences", assessed.get("evidences"));
            entries.add(entry);
        }
        return entries;
    }

    @Transactional(readOnly = true)
    public List<Map<String,Object>> evidences(String reportId) {
        return db.queryForList("SELECT e.id,e.source_url,e.source_role,e.lineage_root,e.locator::text AS locator_json,e.excerpt,e.source_sha256,e.retrieved_at FROM trust_evidences e JOIN reports r ON r.investigation_id=e.investigation_id WHERE r.id=? AND EXISTS(SELECT 1 FROM trust_checks c WHERE c.report_id=r.id AND jsonb_exists(c.evidence_ids,e.id)) ORDER BY e.id", reportId);
    }

    private List<Map<String,Object>> taskEvidences(String reportId, String intendedUse,
                                                    String actionType, Map<String,Object> scope) {
        return db.queryForList("SELECT e.id,e.source_url,e.source_role,e.lineage_root,e.locator::text AS locator_json,e.excerpt,e.source_sha256,e.retrieved_at FROM trust_evidences e JOIN reports r ON r.investigation_id=e.investigation_id WHERE r.id=? AND EXISTS(SELECT 1 FROM trust_checks c WHERE c.report_id=r.id AND c.intended_use=? AND c.action_type=? AND c.scope=?::jsonb AND jsonb_exists(c.evidence_ids,e.id)) ORDER BY e.id",
                reportId, intendedUse, actionType, encode(scope));
    }

    @Transactional(readOnly = true)
    public Map<String,Object> assess(String reportId, String intendedUse, String actionType, Map<String,Object> scope) {
        var claims = db.queryForList("SELECT id,text,'task_verification' AS origin FROM trust_claims WHERE report_id=? AND intended_use=? AND action_type=? AND scope=?::jsonb ORDER BY created_at,id",
                reportId, intendedUse, actionType, encode(scope));
        var checkedReportClaims = db.queryForList("SELECT DISTINCT cl.id,cl.text,'report' AS origin FROM claims cl JOIN trust_checks tc ON tc.claim_id=cl.id WHERE cl.report_id=? AND tc.intended_use=? AND tc.action_type=? AND tc.scope=?::jsonb ORDER BY cl.id",
                reportId, intendedUse, actionType, encode(scope));
        claims.addAll(checkedReportClaims);
        if (claims.isEmpty()) claims.addAll(db.queryForList("SELECT id,text,'report' AS origin FROM claims WHERE report_id=? ORDER BY seq", reportId));
        var rows = db.queryForList("SELECT id,COALESCE(claim_id,trust_claim_id) AS claim_id,dimension,status,reason,evidence_ids::text AS evidence_json,checked_at,specialist_validated FROM trust_checks WHERE report_id=? AND intended_use=? AND action_type=? AND scope=?::jsonb ORDER BY checked_at,id",
                reportId, intendedUse, actionType, encode(scope));
        var byClaim = new LinkedHashMap<String,Object>();
        boolean anyRefuted = false, allSupported = !claims.isEmpty();
        for (var claim : claims) {
            String claimId = claim.get("id").toString();
            var dimensions = new LinkedHashMap<String,Object>();
            var uncertainty = new ArrayList<String>();
            OffsetDateTime checkedAt = null;
            boolean claimRefuted = false, claimSupported = true;
            for (String dimension : DIMENSIONS) {
                var matching = rows.stream().filter(row -> claimId.equals(row.get("claim_id"))
                        && dimension.equals(row.get("dimension"))).toList();
                var states = new HashSet<String>();
                var ids = new TreeSet<String>();
                var evidenceIds = new TreeSet<String>();
                var reasons = new ArrayList<String>();
                for (var row : matching) {
                    states.add(row.get("status").toString()); ids.add(row.get("id").toString());
                    reasons.add(row.get("reason").toString());
                    for (JsonNode node : parse(row.get("evidence_json").toString())) evidenceIds.add(node.asText());
                    OffsetDateTime at = readTime(row.get("checked_at"));
                    if (checkedAt == null || at.isAfter(checkedAt)) checkedAt = at;
                }
                String status = states.isEmpty() ? "not_checked" : states.size() == 1 ? states.iterator().next() : "inconclusive";
                if ("content_authenticity".equals(dimension) && matching.stream().anyMatch(row -> !Boolean.TRUE.equals(row.get("specialist_validated"))))
                    status = "not_checked";
                if (Set.of("not_checked", "inconclusive").contains(status)) uncertainty.add(dimension);
                if (!"content_authenticity".equals(dimension)) {
                    claimRefuted |= "refuted".equals(status);
                    claimSupported &= "supported".equals(status);
                }
                dimensions.put(dimension, Map.of("status", status,
                        "reason", reasons.isEmpty() ? "未运行任务相关检查" : String.join("; ", reasons),
                        "evidence_ids", evidenceIds, "check_ids", ids));
            }
            var assessment = new LinkedHashMap<String,Object>();
            assessment.put("dimensions", dimensions); assessment.put("checked_at", checkedAt);
            assessment.put("scope", scope);
            anyRefuted |= claimRefuted;
            allSupported &= claimSupported;
            byClaim.put(claimId, Map.of("assessment", assessment, "uncertainty", uncertainty,
                    "usage_policy", Map.of("intended_use", intendedUse, "action_types", List.of(actionType),
                            "requires_authorization", true,
                            "decision", claimRefuted ? "condition_not_met" : claimSupported ? "eligible" : "unknown",
                            "recheck_when", "用途、时间、版本、地区或账号范围变化")));
        }
        String decision = anyRefuted ? "condition_not_met" : allSupported ? "eligible" : "unknown";
        return Map.of("claims", byClaim, "claim_rows", claims, "decision", decision,
                "scope", scope, "action_type", actionType,
                "evidences", taskEvidences(reportId, intendedUse, actionType, scope));
    }
}
