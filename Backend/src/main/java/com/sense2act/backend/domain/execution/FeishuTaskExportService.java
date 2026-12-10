package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import java.util.*;

/** One explicitly authorized remote task per verified document. Remote writes belong to the local worker. */
@Service
public class FeishuTaskExportService {
    private final JdbcTemplate db;
    private final TaskVerificationService json;
    @Value("${SENSE2ACT_RUN_MODE:cloud}") private String runMode="cloud";
    @Value("${SENSE2ACT_FEISHU_ENABLED:false}") private boolean regularEnabled=false;
    @Value("${FEISHU_ASSIGNEE_OPEN_ID:}") private String defaultAssignee="";
    @Value("${FEISHU_ASSIGNEES_JSON:}") private String assigneeOptionsJson="";
    @Value("${FEISHU_TASKLIST_GUID:}") private String defaultTasklist="";

    public record Request(String document_hash,String summary,String description,String assignee_open_id,String tasklist_guid) {}
    public record IntakeRequest(int revision,String source_hash,String summary,String description,String assignee_open_id,String tasklist_guid) {}
    public record Receipt(String task_guid) {}
    public record Readback(String task_guid,String summary,String description,String assignee_open_id,String tasklist_guid) {}
    public record Failure(String code) {}

    public FeishuTaskExportService(JdbcTemplate db,TaskVerificationService json) {this.db=db;this.json=json;}

    private Map<String,Object> source(String owner,String documentId) {
        var rows=db.queryForList("SELECT d.id,d.execution_id,d.current_version,v.content_hash,v.content::text AS content_json FROM business_documents d "
            +"JOIN business_document_versions v ON v.document_id=d.id AND v.version=d.current_version AND v.readback_status='verified' "
            +"JOIN agent_executions e ON e.id=d.execution_id AND e.status='succeeded' "
            +"JOIN execution_artifacts a ON a.document_id=d.id AND a.artifact_type='business_document' "
            +"WHERE d.id=? AND d.owner_id=?",documentId,owner);
        if(rows.isEmpty())throw BusinessException.notFound("已核验说明文档不存在");
        return rows.getFirst();
    }
    private boolean enabledMode() {return "interactive".equals(runMode) || ("cloud".equals(runMode) && regularEnabled);}
    private boolean online() {
        return enabledMode() && Boolean.TRUE.equals(db.queryForObject(
            "SELECT EXISTS(SELECT 1 FROM process_heartbeats WHERE name='feishu_local' AND updated_at>now()-interval '45 seconds')",Boolean.class));
    }
    public boolean ready() {return online();}
    public List<Map<String,String>> assigneeChoices() {
        var choices=new ArrayList<Map<String,String>>();
        var seen=new HashSet<String>();
        if(defaultAssignee.matches("ou_[A-Za-z0-9]{8,96}")) {
            choices.add(Map.of("name","我自己（默认负责人）","open_id",defaultAssignee));seen.add(defaultAssignee);
        }
        if(!assigneeOptionsJson.isBlank()) {
            try {
                var entries=json.parse(assigneeOptionsJson);
                if(entries.isArray())for(var entry:entries) {
                    String name=entry.path("name").asText().trim(),id=entry.path("open_id").asText().trim();
                    if(name.length()>0 && name.length()<=50 && id.matches("ou_[A-Za-z0-9]{8,96}") && seen.add(id))
                        choices.add(Map.of("name",name,"open_id",id));
                    if(choices.size()>=20)break;
                }
            } catch(RuntimeException ignored) { /* Invalid local options must not disable manual task creation. */ }
        }
        return choices;
    }
    private Map<String,Object> existing(String owner,String documentId,int version) {
        var rows=db.queryForList("SELECT id,status,task_guid,grant_snapshot::text AS authorization_json,readback::text AS readback_json,last_error,created_at,updated_at "
            +"FROM feishu_task_exports WHERE owner_id=? AND document_id=? AND document_version=?",owner,documentId,version);
        if(rows.isEmpty())return null;
        var row=new LinkedHashMap<String,Object>(rows.getFirst());
        row.put("authorization",json.parse(row.remove("authorization_json").toString()));
        var readback=row.remove("readback_json");
        if(readback!=null)row.put("readback",json.parse(readback.toString()));
        if(row.get("task_guid")!=null)row.put("task_url",url(row.get("task_guid").toString()));
        return row;
    }
    private String url(String guid) {return "https://applink.feishu.cn/client/todo/detail?guid="+guid+"&mode=app";}
    public List<Map<String,Object>> history(String owner,String documentId) {
        if(db.queryForList("SELECT id FROM business_documents WHERE id=? AND owner_id=?",documentId,owner).isEmpty())
            throw BusinessException.notFound("说明文档不存在");
        var rows=db.queryForList("SELECT document_version,status,task_guid,created_at FROM feishu_task_exports WHERE document_id=? AND owner_id=? ORDER BY document_version",documentId,owner);
        for(var row:rows)if(row.get("task_guid")!=null)row.put("task_url",url(row.get("task_guid").toString()));
        return rows;
    }
    public Map<String,Object> preview(String owner,String documentId) {
        var row=source(owner,documentId);
        var content=json.parse(row.get("content_json").toString());
        String body=content.path("body").asText();
        String prefix="依据已保存的业务行动说明书安排后续核查。\n\n";
        String suffix="\n\n请记录实际核查结果；尚未核实的条件不视为已满足。";
        if(body.length()>2400)body=body.substring(0,2400)+"\n\n（说明文档正文较长，此处仅包含前段；完整版本仍在 Sense2Act。）";
        return Map.of("available",online(),"assignees",assigneeChoices(),"proposal",Map.of("document_hash",row.get("content_hash"),
            "summary",content.path("title").asText(),"description",prefix+body+suffix,
            "assignee_open_id",defaultAssignee,"tasklist_guid",defaultTasklist),
            "export",Objects.requireNonNullElseGet(existing(owner,documentId,((Number)row.get("current_version")).intValue()),Map::of));
    }
    private Map<String,Object> existingIntake(String owner,String intakeId) {
        var rows=db.queryForList("SELECT id,status,task_guid,grant_snapshot::text AS authorization_json,readback::text AS readback_json,last_error,created_at,updated_at "
            +"FROM feishu_task_exports WHERE owner_id=? AND intake_id=?",owner,intakeId);
        if(rows.isEmpty())return Map.of();
        var result=new LinkedHashMap<String,Object>(rows.getFirst());
        result.put("authorization",json.parse(result.remove("authorization_json").toString()));
        var readback=result.remove("readback_json");
        if(readback!=null)result.put("readback",json.parse(readback.toString()));
        if(result.get("task_guid")!=null)result.put("task_url",url(result.get("task_guid").toString()));
        return result;
    }
    public Map<String,Object> previewIntake(String owner,String intakeId) {
        var rows=db.queryForList("SELECT id FROM agent_task_intakes WHERE id=? AND owner_id=? AND kind='feishu'",intakeId,owner);
        if(rows.isEmpty())throw BusinessException.notFound("飞书任务对话不存在");
        return Map.of("available",online(),"export",existingIntake(owner,intakeId),"assignees",assigneeChoices());
    }
    @Transactional
    public Map<String,Object> authorizeIntake(String owner,String intakeId,IntakeRequest request) {
        var rows=db.queryForList("SELECT report_id,revision,source_hash,status FROM agent_task_intakes WHERE id=? AND owner_id=? AND kind='feishu' FOR UPDATE",intakeId,owner);
        if(rows.isEmpty())throw BusinessException.notFound("飞书任务对话不存在");
        var intake=rows.getFirst();
        if(!online())throw BusinessException.conflict("飞书任务执行服务未就绪");
        if(request==null || !"ready".equals(intake.get("status")) || request.revision()!=((Number)intake.get("revision")).intValue()
                || !Objects.equals(request.source_hash(),intake.get("source_hash"))
                || !Objects.equals(request.source_hash(),json.sourceHash(intake.get("report_id").toString())))
            throw BusinessException.conflict("任务草稿或调查材料已变化");
        String summary=Objects.toString(request.summary(),"").trim(),description=Objects.toString(request.description(),"").trim();
        String assignee=Objects.toString(request.assignee_open_id(),"").trim(),tasklist=Objects.toString(request.tasklist_guid(),"").trim();
        if(summary.length()<4 || summary.length()>180 || description.length()<30 || description.length()>2800)
            throw BusinessException.badRequest("飞书任务标题或正文长度不符合要求");
        if(!assignee.matches("ou_[A-Za-z0-9]{8,96}") || (!tasklist.isEmpty() && !tasklist.matches("[A-Za-z0-9_-]{8,100}")))
            throw BusinessException.badRequest("飞书负责人或清单编号格式不正确");
        var grant=Map.of("intake_id",intakeId,"report_id",intake.get("report_id"),"report_hash",request.source_hash(),
            "summary",summary,"description",description,"assignee_open_id",assignee,"tasklist_guid",tasklist);
        String hash=json.hash(grant),id=IdGen.next("fex");
        db.update("INSERT INTO feishu_task_exports(id,intake_id,owner_id,grant_snapshot,authorization_hash,client_token,status) "
            +"VALUES (?,?,?,?::jsonb,?,?,'queued') ON CONFLICT(intake_id) DO NOTHING",
            id,intakeId,owner,json.encode(grant),hash,id);
        var current=existingIntake(owner,intakeId);
        if(current.isEmpty() || !hash.equals(json.hash(current.get("authorization"))))
            throw BusinessException.conflict("该草稿已有另一版飞书任务授权，请先核对记录");
        return current;
    }
    @Transactional
    public Map<String,Object> authorize(String owner,String documentId,Request request) {
        var source=source(owner,documentId);
        if(!online())throw BusinessException.conflict("飞书任务执行服务未就绪");
        if(request==null || !Objects.equals(source.get("content_hash"),request.document_hash()))throw BusinessException.conflict("说明文档版本已变化");
        String summary=Objects.toString(request.summary(),"").trim();
        String description=Objects.toString(request.description(),"").trim();
        String assignee=Objects.toString(request.assignee_open_id(),"").trim();
        String tasklist=Objects.toString(request.tasklist_guid(),"").trim();
        if(summary.length()<4 || summary.length()>180 || description.length()<30 || description.length()>2800)
            throw BusinessException.badRequest("飞书任务标题或正文长度不符合要求");
        if(!assignee.matches("ou_[A-Za-z0-9]{8,96}") || (!tasklist.isEmpty() && !tasklist.matches("[A-Za-z0-9_-]{8,100}")))
            throw BusinessException.badRequest("飞书负责人或清单编号格式不正确");
        int version=((Number)source.get("current_version")).intValue();
        var grant=Map.of("document_id",documentId,"document_version",version,"document_hash",request.document_hash(),"summary",summary,
            "description",description,"assignee_open_id",assignee,"tasklist_guid",tasklist);
        String grantHash=json.hash(grant),id=IdGen.next("fex");
        db.update("INSERT INTO feishu_task_exports(id,document_id,document_version,document_hash,owner_id,grant_snapshot,authorization_hash,client_token,status) "
            +"VALUES (?,?,?,?,?,?::jsonb,?,?,'queued') ON CONFLICT(document_id,document_version) WHERE document_id IS NOT NULL DO NOTHING",
            id,documentId,version,request.document_hash(),owner,json.encode(grant),grantHash,id);
        var current=existing(owner,documentId,version);
        if(current==null || !grantHash.equals(json.hash(current.get("authorization"))))
            throw BusinessException.conflict("该说明文档已有另一版飞书任务授权；请先核对记录");
        return current;
    }
    private void requireLocal() {if(!enabledMode())throw BusinessException.conflict("本机飞书任务服务未启用");}
    public List<Map<String,Object>> nextInternal() {
        requireLocal();
        return db.queryForList("SELECT id,status,task_guid,grant_snapshot::text AS authorization_json,client_token FROM feishu_task_exports "
            +"WHERE status='queued' OR (status='running' AND task_guid IS NOT NULL) "
            +"ORDER BY CASE WHEN task_guid IS NOT NULL THEN 0 ELSE 1 END,created_at,id LIMIT 1");
    }
    @Transactional
    public Map<String,Object> claimInternal(String id) {
        requireLocal();
        var rows=db.queryForList("SELECT id,status,task_guid,grant_snapshot::text AS authorization_json,client_token FROM feishu_task_exports WHERE id=? FOR UPDATE",id);
        if(rows.isEmpty())throw BusinessException.notFound("飞书任务授权不存在");
        var row=rows.getFirst();
        if(!"queued".equals(row.get("status")))throw BusinessException.conflict("飞书任务已被领取");
        db.update("UPDATE feishu_task_exports SET status='running',updated_at=now() WHERE id=?",id);
        return Map.of("id",id,"authorization",json.parse(row.get("authorization_json").toString()),"client_token",row.get("client_token"));
    }
    @Transactional
    public Map<String,Object> receiptInternal(String id,Receipt receipt) {
        requireLocal();
        if(receipt==null || receipt.task_guid()==null || !receipt.task_guid().matches("[A-Za-z0-9-]{8,100}"))
            throw BusinessException.badRequest("飞书任务编号无效");
        var rows=db.queryForList("SELECT status,task_guid FROM feishu_task_exports WHERE id=? FOR UPDATE",id);
        if(rows.isEmpty())throw BusinessException.notFound("飞书任务授权不存在");
        var row=rows.getFirst();
        if(!"running".equals(row.get("status")) || (row.get("task_guid")!=null && !receipt.task_guid().equals(row.get("task_guid"))))
            throw BusinessException.conflict("飞书任务回执与授权状态不符");
        db.update("UPDATE feishu_task_exports SET task_guid=?,updated_at=now() WHERE id=?",receipt.task_guid(),id);
        return Map.of("id",id,"task_guid",receipt.task_guid());
    }
    @Transactional
    public Map<String,Object> verifyInternal(String id,Readback readback) {
        requireLocal();
        var rows=db.queryForList("SELECT status,task_guid,grant_snapshot::text AS authorization_json FROM feishu_task_exports WHERE id=? FOR UPDATE",id);
        if(rows.isEmpty())throw BusinessException.notFound("飞书任务授权不存在");
        var row=rows.getFirst();
        if(!"running".equals(row.get("status")) || row.get("task_guid")==null || readback==null
                || !row.get("task_guid").equals(readback.task_guid()))throw BusinessException.conflict("飞书任务回读状态不符");
        JsonNode grant=json.parse(row.get("authorization_json").toString());
        if(!grant.path("summary").asText().equals(readback.summary())
                || !grant.path("description").asText().equals(readback.description())
                || !grant.path("assignee_open_id").asText().equals(readback.assignee_open_id())
                || !grant.path("tasklist_guid").asText().equals(readback.tasklist_guid()))
            throw BusinessException.conflict("飞书任务回读内容与授权不一致");
        var checked=Map.of("method","feishu_api_independent_readback","task_guid",readback.task_guid(),
            "fields_matched",true,"authorization_hash",json.hash(grant));
        db.update("UPDATE feishu_task_exports SET status='verified',readback=?::jsonb,last_error=NULL,updated_at=now() WHERE id=?",json.encode(checked),id);
        return Map.of("id",id,"status","verified","task_url",url(readback.task_guid()));
    }
    @Transactional
    public Map<String,Object> needsReviewInternal(String id,Failure failure) {
        requireLocal();
        String code=failure==null?"unknown":Objects.toString(failure.code(),"unknown").replaceAll("[^a-z0-9_]","");
        if(code.isBlank())code="unknown";
        db.update("UPDATE feishu_task_exports SET status='needs_review',last_error=?,updated_at=now() WHERE id=? AND status='running'",code,id);
        return Map.of("id",id,"status","needs_review");
    }
    @Scheduled(fixedDelay=60000)
    public void recoverUnknownWrites() {
        if(!enabledMode())return;
        db.update("UPDATE feishu_task_exports SET status='needs_review',last_error='create_result_unknown',updated_at=now() "
            +"WHERE status='running' AND task_guid IS NULL AND updated_at<now()-interval '2 minutes'");
    }
}
