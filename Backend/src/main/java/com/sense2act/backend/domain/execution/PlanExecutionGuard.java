package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.BusinessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import java.time.Instant;
import java.util.*;

/** Rechecks the confirmed plan at authorization, dispatch and business write. */
@Component
public class PlanExecutionGuard {
    private final JdbcTemplate db;
    private final TaskVerificationService verifier;
    public PlanExecutionGuard(JdbcTemplate db, TaskVerificationService verifier) {
        this.db=db; this.verifier=verifier;
    }
    private Map<String,Object> plan(String id) {
        var rows=db.queryForList("SELECT p.*,e.report_id,e.requested_by,e.parent_document_id,e.base_document_hash FROM agent_plans p JOIN agent_executions e ON e.id=p.execution_id WHERE p.execution_id=?",id);
        return rows.isEmpty()?null:rows.getFirst();
    }
    private String sourceHash(Map<String,Object> p) {
        String original=p.get("report_id").toString();
        String effective=Objects.toString(p.get("followup_report_id"),original);
        var source=new LinkedHashMap<String,Object>();source.put("original",verifier.sourceHash(original));source.put("effective",verifier.sourceHash(effective));
        if(p.get("parent_document_id")!=null)source.put("base_document_hash",p.get("base_document_hash"));
        return verifier.hash(source);
    }
    private JsonNode binding(Map<String,Object> p) {return verifier.parse(p.get("binding").toString());}
    public static boolean versionValid(JsonNode binding,int revision,String sourceHash,Instant now) {
        try {
            return binding.path("revision").asInt(-1)==revision
                && binding.path("source_hash").asText().equals(sourceHash)
                && Instant.parse(binding.path("expires_at").asText()).isAfter(now)
                && !binding.path("assessment_version").asText().isBlank();
        } catch(RuntimeException invalid) {return false;}
    }
    private boolean valid(Map<String,Object> p) {
        var b=binding(p);
        return versionValid(b,((Number)p.get("revision")).intValue(),sourceHash(p),Instant.now())
            && Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM users WHERE id=? AND role IN ('admin','analyst'))",Boolean.class,p.get("requested_by")))
            && Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM users WHERE id=? AND role IN ('admin','analyst'))",Boolean.class,b.path("grant").path("assignee_id").asText()))
            && b.path("assessment_version").asText().equals(verifier.parse(p.get("assessment").toString()).path("assessment_version").asText());
    }
    public boolean assertGrant(String id,ExecutionIntentService.WorkItemGrant grant) {
        var p=plan(id);if(p==null)return false;
        if(!"granting".equals(p.get("state")) || !valid(p)
            || !binding(p).path("grant").equals(verifier.parse(verifier.encode(grant))))
            throw BusinessException.conflict("计划任务必须确认当前草稿，不能使用旧授权入口或替换参数");
        return true;
    }
    public void assertStart(String id) {
        var p=plan(id);if(p==null)return;
        if(!"approved".equals(p.get("state")) || !valid(p)) {
            db.update("UPDATE agent_executions SET status='waiting_user',last_error='计划授权失效，请重新核验并确认',updated_at=now() WHERE id=? AND status='queued'",id);
            db.update("UPDATE agent_plans SET state='needs_review',error='材料、版本或授权有效期发生变化',updated_at=now() WHERE execution_id=?",id);
            throw BusinessException.conflict("计划授权失效，未开始网页操作");
        }
    }
    public void assertWrite(String id) {
        var p=plan(id);if(p==null)return;
        if(!"approved".equals(p.get("state")) || !valid(p))
            throw BusinessException.conflict("资料或授权已变化，本次业务写入已停止，请重新核验");
    }
}
