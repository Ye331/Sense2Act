package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.transaction.annotation.Transactional;
import java.util.*;

/** Immutable, owner-scoped document snapshots. Saving and readback are separate. */
@Service
public class BusinessDocumentService {
    private final JdbcTemplate db;
    private final TaskVerificationService verifier;
    private final PlanExecutionGuard guard;
    @Value("${SENSE2ACT_RUN_MODE:cloud}") private String runMode="cloud";
    public BusinessDocumentService(JdbcTemplate db,TaskVerificationService verifier,PlanExecutionGuard guard) {
        this.db=db;this.verifier=verifier;this.guard=guard;
    }
    private Map<String,Object> task(String owner,String execution,boolean lock) {
        var rows=db.queryForList("SELECT id,status,report_id,parent_document_id,base_document_version,base_document_hash,authorization_snapshot::text AS authorization FROM agent_executions WHERE id=? AND requested_by=?"+(lock?" FOR UPDATE":""),execution,owner);
        if(rows.isEmpty())throw BusinessException.notFound("任务不存在");return rows.getFirst();
    }
    private JsonNode document(Map<String,Object> task) {
        var authorization=verifier.parse(task.get("authorization").toString());
        if(!authorization.path("action").asText().equals("create_business_document") || !authorization.path("document").isObject())
            throw BusinessException.conflict("任务没有说明文档授权");
        return authorization.path("document");
    }
    public Map<String,Object> preview(String owner,String execution) {
        var task=task(owner,execution,false);
        return Map.of("execution_id",execution,"status",task.get("status"),"document",document(task));
    }
    @Transactional
    public Map<String,Object> save(String owner,String execution) {
        var task=task(owner,execution,true);var content=document(task);
        if(!"running".equals(task.get("status")))throw BusinessException.conflict("执行器尚未开始或本次执行已经停止");
        guard.assertWrite(execution);
        if(task.get("parent_document_id")!=null) {
            String id=task.get("parent_document_id").toString();
            var parent=db.queryForList("SELECT current_version FROM business_documents WHERE id=? AND owner_id=? FOR UPDATE",id,owner);
            if(parent.isEmpty())throw BusinessException.notFound("原说明文档不存在");
            var existingVersion=db.queryForList("SELECT version FROM business_document_versions WHERE execution_id=?",execution);
            if(!existingVersion.isEmpty())return Map.of("id",id,"version",existingVersion.getFirst().get("version"));
            int base=((Number)task.get("base_document_version")).intValue();
            if(((Number)parent.getFirst().get("current_version")).intValue()!=base)throw BusinessException.conflict("原文档版本已变化，请重新起草");
            var prior=detail(owner,id,base);
            if(!Objects.equals(prior.get("content_hash"),task.get("base_document_hash")))throw BusinessException.conflict("原文档摘要已变化，请重新起草");
            int next=base+1;
            db.update("INSERT INTO business_document_versions(document_id,version,content,content_hash,execution_id,base_hash,authorization_hash,change_summary) VALUES (?,?,?::jsonb,?,?,?,?,?)",
                id,next,verifier.encode(content),verifier.hash(content),execution,task.get("base_document_hash"),verifier.hash(verifier.parse(task.get("authorization").toString())),content.path("change_reason").asText("按用户要求修订"));
            return Map.of("id",id,"version",next);
        }
        var existing=db.queryForList("SELECT id FROM business_documents WHERE execution_id=? AND owner_id=?",execution,owner);
        if(!existing.isEmpty())return Map.of("id",existing.getFirst().get("id"),"version",1);
        String id=IdGen.next("bdc");
        db.update("INSERT INTO business_documents(id,owner_id,execution_id,report_id) VALUES (?,?,?,?)",id,owner,execution,task.get("report_id"));
        db.update("INSERT INTO business_document_versions(document_id,version,content,content_hash,execution_id,authorization_hash) VALUES (?,1,?::jsonb,?,?,?)",id,verifier.encode(content),verifier.hash(content),execution,verifier.hash(verifier.parse(task.get("authorization").toString())));
        return Map.of("id",id,"version",1);
    }
    public Map<String,Object> detail(String owner,String id) {
        return detail(owner,id,null);
    }
    public Map<String,Object> detail(String owner,String id,Integer version) {
        var rows=db.queryForList("SELECT d.id,d.execution_id,d.report_id,d.created_at,d.current_version,v.version,v.execution_id AS version_execution_id,v.content::text AS content_json,v.content_hash,v.base_hash,v.readback_status,v.change_summary FROM business_documents d JOIN business_document_versions v ON v.document_id=d.id AND v.version=COALESCE(?,d.current_version) WHERE d.id=? AND d.owner_id=? AND v.readback_status='verified'",version,id,owner);
        if(rows.isEmpty())throw BusinessException.notFound("说明文档不存在");
        var result=new LinkedHashMap<>(rows.getFirst());result.put("document",verifier.parse(result.remove("content_json").toString()));return result;
    }
    public List<Map<String,Object>> versions(String owner,String id) {
        if(db.queryForList("SELECT id FROM business_documents WHERE id=? AND owner_id=?",id,owner).isEmpty())throw BusinessException.notFound("说明文档不存在");
        return db.queryForList("SELECT version,content_hash,base_hash,change_summary,created_at FROM business_document_versions WHERE document_id=? AND readback_status='verified' ORDER BY version DESC",id);
    }
    public List<Map<String,Object>> findInternal(String execution) {
        return db.queryForList("SELECT document_id AS id FROM business_document_versions WHERE execution_id=?",execution);
    }
    public List<Map<String,Object>> queuedLocal() {
        requireLocalMode();
        return db.queryForList("SELECT id,requested_by FROM agent_executions WHERE status='queued' AND authorization_snapshot->>'action'='create_business_document' ORDER BY created_at,id LIMIT 1");
    }
    public List<Map<String,Object>> recoverableLocal() {
        requireLocalMode();
        return db.queryForList("SELECT e.id,v.document_id FROM agent_executions e LEFT JOIN business_document_versions v ON v.execution_id=e.id WHERE e.status='running' AND e.authorization_snapshot->>'action'='create_business_document' ORDER BY e.updated_at LIMIT 1");
    }
    @Transactional
    public Map<String,Object> saveInternal(String execution) {
        requireLocalMode();
        var rows=db.queryForList("SELECT requested_by FROM agent_executions WHERE id=?",execution);
        if(rows.isEmpty())throw BusinessException.notFound("任务不存在");
        return save(rows.getFirst().get("requested_by").toString(),execution);
    }
    private void requireLocalMode() {
        if(!"interactive".equals(runMode))throw BusinessException.conflict("本机文档执行服务未启用");
    }
    @Transactional
    public Map<String,Object> verify(String execution,String id,String runtimeId) {
        if(runtimeId==null || !runtimeId.matches("[A-Za-z0-9_-]{8,100}"))throw BusinessException.badRequest("需要实际执行编号");
        var tasks=db.queryForList("SELECT requested_by FROM agent_executions WHERE id=? FOR UPDATE",execution);
        if(tasks.isEmpty())throw BusinessException.notFound("任务不存在");
        String owner=tasks.getFirst().get("requested_by").toString();
        var task=task(owner,execution,false);
        var versionRows=db.queryForList("SELECT version,content::text AS content_json,content_hash,readback_status FROM business_document_versions WHERE document_id=? AND execution_id=? FOR UPDATE",id,execution);
        if(versionRows.isEmpty())throw BusinessException.conflict("文档不属于本次任务");
        var saved=versionRows.getFirst();
        if(!Set.of("running","verifying","succeeded").contains(task.get("status")))throw BusinessException.conflict("任务当前不可回读验收");
        var expected=document(task);var actual=verifier.parse(saved.get("content_json").toString());
        if(!expected.equals(actual) || !verifier.hash(actual).equals(saved.get("content_hash")))throw BusinessException.conflict("文档正文、引用或范围与授权不一致");
        if(!"succeeded".equals(task.get("status"))) {
            int version=((Number)saved.get("version")).intValue();
            if(version>1) {
                int changed=db.update("UPDATE business_documents SET current_version=? WHERE id=? AND owner_id=? AND current_version=?",version,id,owner,version-1);
                if(changed!=1)throw BusinessException.conflict("原文档版本已变化，回读未切换当前版本");
            }
            db.update("UPDATE business_document_versions SET readback_status='verified' WHERE document_id=? AND version=?",id,version);
            db.update("INSERT INTO execution_artifacts(id,execution_id,artifact_type,target_system,document_id,display_name,verification) VALUES (?,?,'business_document','sense2act_documents',?,?,?::jsonb)",IdGen.next("art"),execution,id,actual.path("title").asText(),verifier.encode(Map.of("method","independent_database_readback","content_hash",saved.get("content_hash"),"runtime_execution_id",runtimeId,"executor_kind",runtimeId.startsWith("localdoc_")?"local_document":"cloud_browser","fields_matched",true)));
            db.update("UPDATE agent_executions SET status='succeeded',outcome='document_created',last_error=NULL,updated_at=now() WHERE id=?",execution);
            db.update("INSERT INTO execution_events(execution_id,seq,phase,summary) SELECT ?,COALESCE(MAX(seq),0)+1,'artifact_verified','说明文档已独立回读，正文、引用快照及范围与授权一致' FROM execution_events WHERE execution_id=?",execution,execution);
        }
        return Map.of("id",execution,"status","succeeded","document_id",id);
    }
    public String markdown(String owner,String id) {return markdown(owner,id,null);}
    public String markdown(String owner,String id,Integer version) {
        var saved=detail(owner,id,version);var content=(JsonNode)saved.get("document");
        StringBuilder out=new StringBuilder("# ").append(content.path("title").asText()).append("\n\n").append(content.path("body").asText()).append("\n\n## 适用范围\n");
        var scope=content.path("scope");
        for(String key:List.of("time","region","account","version")) {
            String label=Map.of("time","时间","region","地区","account","账号","version","版本").get(key);
            String value=scope.path(key).asText("unknown");if(value.equals("unknown"))value="尚未核实";
            if(!Set.of("not_applicable","not_specified","").contains(value))out.append("\n- ").append(label).append("：").append(value);
        }
        out.append("\n\n## 依据快照\n");
        int index=0;
        for(var citation:content.path("citations")) {
            out.append("\n### 依据 ").append(++index).append("\n\n").append(citation.path("excerpt").asText("媒体比对记录")).append("\n\n");
            if(citation.has("url"))out.append(citation.path("url").asText()).append("\n");
            out.append("定位：").append(citation.path("locator")).append("\n");
        }
        return out.append("\n版本：").append(saved.get("version")).append("\n内容摘要：").append(saved.get("content_hash")).append("\n").toString();
    }
}
