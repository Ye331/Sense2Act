package com.sense2act.backend.domain.execution;

import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import java.util.*;

@Service
public class AgentConversationService {
    private final JdbcTemplate db;
    private final AgentPlanService plans;
    private final ExecutionIntentService executions;
    public AgentConversationService(JdbcTemplate db,AgentPlanService plans,ExecutionIntentService executions) {
        this.db=db;this.plans=plans;this.executions=executions;
    }
    private void require(boolean okay,String message) {if(!okay)throw BusinessException.conflict(message);}
    private Map<String,Object> root(String owner,String id,boolean lock) {
        var rows=db.queryForList("SELECT id,report_id,instruction,status,root_execution_id,context_snapshot::text AS context_json FROM agent_executions WHERE id=? AND requested_by=?"+(lock?" FOR UPDATE":""),id,owner);
        if(rows.isEmpty())throw BusinessException.notFound("任务不存在");
        require(rows.getFirst().get("root_execution_id")==null,"请在原任务中继续对话");
        return rows.getFirst();
    }
    private void ensure(String owner,String id,String report) {
        db.update("INSERT INTO agent_conversations(root_execution_id,owner_id,report_id) VALUES (?,?,?) ON CONFLICT(root_execution_id) DO NOTHING",id,owner,report);
    }
    public Map<String,Object> state(String owner,String id) {
        var task=root(owner,id,false);
        var children=db.queryForList("SELECT id,status FROM agent_executions WHERE root_execution_id=? ORDER BY created_at DESC,id DESC LIMIT 1",id);
        var documents=db.queryForList("SELECT id,current_version FROM business_documents WHERE execution_id=? AND owner_id=?",id,owner);
        var result=new LinkedHashMap<String,Object>();
        result.put("root_execution_id",id);result.put("active_execution_id",children.isEmpty()?id:children.getFirst().get("id"));
        result.put("active_status",children.isEmpty()?task.get("status"):children.getFirst().get("status"));
        String activeId=result.get("active_execution_id").toString();
        var plan=db.queryForList("SELECT state FROM agent_plans WHERE execution_id=?",activeId);
        result.put("active_plan_state",plan.isEmpty()?"not_requested":plan.getFirst().get("state"));
        result.put("document_id",documents.isEmpty()?null:documents.getFirst().get("id"));
        result.put("current_version",documents.isEmpty()?null:documents.getFirst().get("current_version"));
        return result;
    }
    public List<Map<String,Object>> messages(String owner,String id) {
        root(owner,id,false);
        return db.queryForList("SELECT id,execution_id,role,content,plan_revision,document_version,created_at FROM agent_conversation_messages WHERE root_execution_id=? ORDER BY id",id);
    }
    @Transactional
    public Map<String,Object> send(String owner,String id,String content,String key) {
        var task=root(owner,id,true);
        require(content!=null && !content.isBlank() && content.length()<=4000,"消息需要 1–4000 字");
        require(key!=null && key.matches("[A-Za-z0-9_-]{8,80}"),"需要有效请求编号");
        ensure(owner,id,Objects.toString(task.get("report_id"),null));
        var existing=db.queryForList("SELECT content FROM agent_conversation_messages WHERE root_execution_id=? AND request_key=?",id,key);
        if(!existing.isEmpty()) {
            require(content.strip().equals(existing.getFirst().get("content")),"幂等键对应的消息不同");
            return state(owner,id);
        }
        var current=db.queryForList("SELECT id,status FROM agent_executions WHERE root_execution_id=? ORDER BY created_at DESC,id DESC LIMIT 1",id);
        if(!current.isEmpty() && Set.of("waiting_user","queued","running","verifying").contains(current.getFirst().get("status"))) {
            var child=current.getFirst();
            require("waiting_user".equals(child.get("status")),"请等待当前修订完成");
            String childId=child.get("id").toString();
            var result=plans.supplement(owner,childId,content,key);
            db.update("INSERT INTO agent_conversation_messages(root_execution_id,execution_id,role,content,request_key,plan_revision) VALUES (?,?,?,?,?,?)",id,childId,"user",content.strip(),key,result.get("revision"));
            return state(owner,id);
        }
        if("waiting_user".equals(task.get("status"))) {
            var result=plans.supplement(owner,id,content,key);
            db.update("INSERT INTO agent_conversation_messages(root_execution_id,execution_id,role,content,request_key,plan_revision) VALUES (?,?,?,?,?,?)",id,id,"user",content.strip(),key,result.get("revision"));
            return state(owner,id);
        }
        require("succeeded".equals(task.get("status")),"当前任务不能接收修订要求");
        var docs=db.queryForList("SELECT id,current_version FROM business_documents WHERE execution_id=? AND owner_id=? FOR UPDATE",id,owner);
        require(!docs.isEmpty(),"原任务没有可修订的说明文档");
        String documentId=docs.getFirst().get("id").toString();
        int version=((Number)docs.getFirst().get("current_version")).intValue();
        require(!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM business_document_versions WHERE document_id=? AND readback_status='pending')",Boolean.class,documentId)),"上轮保存结果待核，请先检查该版本后继续修订");
        var base=db.queryForMap("SELECT content_hash FROM business_document_versions WHERE document_id=? AND version=? AND readback_status='verified'",documentId,version);
        String childId=IdGen.next("exe");
        String goal="修订原任务已保存的说明文档。原目标："+task.get("instruction")+"\n本轮修改要求："+content.strip();
        String fingerprint=plans.hashRequest(id,documentId,version,content.strip());
        db.update("INSERT INTO agent_executions(id,requested_by,report_id,instruction,idempotency_key,request_hash,context_snapshot,authorization_snapshot,status,root_execution_id,parent_document_id,base_document_version,base_document_hash) VALUES (?,?,?,?,?,?,?::jsonb,'{}'::jsonb,'waiting_user',?,?,?,?)",
            childId,owner,task.get("report_id"),goal,"revision_"+key,fingerprint,task.get("context_json"),id,documentId,version,base.get("content_hash"));
        db.update("INSERT INTO execution_events(execution_id,seq,phase,summary) VALUES (?,1,'revision_requested','用户在原任务要求修订已保存的说明文档')",childId);
        var planned=plans.request(owner,childId,false);
        db.update("INSERT INTO agent_conversation_messages(root_execution_id,execution_id,role,content,request_key,plan_revision,document_version) VALUES (?,?,?,?,?,?,?)",id,childId,"user",content.strip(),key,planned.get("revision"),version);
        db.update("UPDATE agent_conversations SET document_id=? WHERE root_execution_id=?",documentId,id);
        return state(owner,id);
    }
}
