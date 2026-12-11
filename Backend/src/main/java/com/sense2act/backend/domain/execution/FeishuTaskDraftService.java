package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.BusinessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import java.util.*;

/** A model may propose fields, but only the owner can authorize the external write. */
@Service
public class FeishuTaskDraftService {
    private final JdbcTemplate db;
    private final TaskVerificationService json;
    private final FeishuTaskExportService exports;
    public record Request(String instruction,Boolean regenerate) {}
    public record Proposal(int revision,List<String> summary_options,String description,
                           String suggested_assignee_open_id,String question) {}

    public FeishuTaskDraftService(JdbcTemplate db,TaskVerificationService json,FeishuTaskExportService exports) {
        this.db=db;this.json=json;this.exports=exports;
    }
    private boolean online() {
        return exports.ready() && Boolean.TRUE.equals(db.queryForObject(
            "SELECT EXISTS(SELECT 1 FROM process_heartbeats WHERE name='feishu_draft_local' AND updated_at>now()-interval '45 seconds')",Boolean.class));
    }
    private Map<String,Object> row(String owner,String document) {
        var rows=db.queryForList("SELECT document_id,revision,instruction,document_hash,status,proposal::text AS proposal_json,updated_at "
            +"FROM feishu_task_drafts WHERE document_id=? AND owner_id=?",document,owner);
        if(rows.isEmpty())return Map.of();
        var result=new LinkedHashMap<String,Object>(rows.getFirst());
        var proposal=result.remove("proposal_json");
        if(proposal!=null)result.put("proposal",json.parse(proposal.toString()));
        return result;
    }
    public Map<String,Object> preview(String owner,String document) {
        var export=exports.preview(owner,document); // same verified document and owner boundary as the external write
        var current=row(owner,document);
        var hash=((Map<?,?>)export.get("proposal")).get("document_hash");
        return Map.of("available",online(),"assignees",exports.assigneeChoices(),
            "draft",Objects.equals(current.get("document_hash"),hash)?current:Map.of());
    }
    @Transactional
    public Map<String,Object> request(String owner,String document,Request request) {
        var export=exports.preview(owner,document);
        if(!online())throw BusinessException.conflict("飞书任务起草服务未就绪");
        if(!((Map<?,?>)export.get("export")).isEmpty())throw BusinessException.conflict("该文档已有飞书任务授权");
        String instruction=request==null?"":Objects.toString(request.instruction(),"").trim();
        if(instruction.length()<4 || instruction.length()>1200)throw BusinessException.badRequest("请用 4–1200 字说明要安排的飞书任务");
        String hash=((Map<?,?>)export.get("proposal")).get("document_hash").toString();
        var current=row(owner,document);
        if(!Boolean.TRUE.equals(request.regenerate()) && !current.isEmpty() && hash.equals(current.get("document_hash")) && instruction.equals(current.get("instruction")) &&
                Set.of("queued","running","ready").contains(current.get("status")))return current;
        if(current.isEmpty()) db.update("INSERT INTO feishu_task_drafts(document_id,owner_id,revision,instruction,document_hash,status) "
            +"VALUES (?,?,1,?,?,'queued')",document,owner,instruction,hash);
        else db.update("UPDATE feishu_task_drafts SET revision=revision+1,instruction=?,document_hash=?,status='queued',proposal=NULL,updated_at=now() "
            +"WHERE document_id=? AND owner_id=?",instruction,hash,document,owner);
        return row(owner,document);
    }
    public List<Map<String,Object>> nextInternal() {
        if(!exports.ready())return List.of();
        return db.queryForList("SELECT document_id,revision FROM feishu_task_drafts WHERE status='queued' ORDER BY updated_at LIMIT 1");
    }
    @Transactional
    public Map<String,Object> claimInternal(String document,int revision) {
        var rows=db.queryForList("SELECT owner_id,revision,instruction,document_hash,status FROM feishu_task_drafts WHERE document_id=? FOR UPDATE",document);
        if(rows.isEmpty())throw BusinessException.notFound("飞书任务草稿不存在");
        var row=rows.getFirst();
        if(!exports.ready() || !"queued".equals(row.get("status")) || ((Number)row.get("revision")).intValue()!=revision)
            throw BusinessException.conflict("飞书任务草稿版本已变化");
        var content=db.queryForMap("SELECT v.content::text AS content_json,v.content_hash FROM business_documents d "
            +"JOIN business_document_versions v ON v.document_id=d.id AND v.version=d.current_version AND v.readback_status='verified' WHERE d.id=? AND d.owner_id=?",document,row.get("owner_id"));
        if(!row.get("document_hash").equals(content.get("content_hash")))throw BusinessException.conflict("说明文档摘要已变化");
        db.update("UPDATE feishu_task_drafts SET status='running',updated_at=now() WHERE document_id=?",document);
        JsonNode saved=json.parse(content.get("content_json").toString());
        String body=saved.path("body").asText();if(body.length()>4500)body=body.substring(0,4500);
        return Map.of("document_id",document,"revision",revision,"instruction",row.get("instruction"),
            "document_hash",row.get("document_hash"),"title",saved.path("title").asText(),"body",body,
            "assignees",exports.assigneeChoices());
    }
    @Transactional
    public Map<String,Object> completeInternal(String document,Proposal proposal) {
        var rows=db.queryForList("SELECT revision,status FROM feishu_task_drafts WHERE document_id=? FOR UPDATE",document);
        if(rows.isEmpty())throw BusinessException.notFound("飞书任务草稿不存在");
        var row=rows.getFirst();
        if(proposal==null || !"running".equals(row.get("status")) || ((Number)row.get("revision")).intValue()!=proposal.revision())
            throw BusinessException.conflict("飞书任务草稿版本已变化");
        var options=proposal.summary_options();
        if(options==null || options.isEmpty() || options.size()>3 || options.stream().anyMatch(s->s==null || s.trim().length()<4 || s.trim().length()>180)
                || proposal.description()==null || proposal.description().trim().length()<30 || proposal.description().trim().length()>2800)
            throw BusinessException.badRequest("飞书任务草稿内容无效");
        String assignee=Objects.toString(proposal.suggested_assignee_open_id(),"").trim();
        if(!assignee.isEmpty() && exports.assigneeChoices().stream().noneMatch(choice->choice.get("open_id").equals(assignee)))
            throw BusinessException.badRequest("负责人建议不在已配置候选中");
        String question=Objects.toString(proposal.question(),"").trim();
        if(question.length()>300)throw BusinessException.badRequest("追问过长");
        var internalId=java.util.regex.Pattern.compile("\\b(?:bdc|fex|exe|rep|inv|ou)_[A-Za-z0-9_-]+\\b");
        if(internalId.matcher(proposal.description()).find() || internalId.matcher(question).find()
                || options.stream().anyMatch(s->internalId.matcher(s).find()))
            throw BusinessException.badRequest("飞书任务用户文案包含内部编号");
        var saved=Map.of("summary_options",options.stream().map(String::trim).toList(),
            "description",proposal.description().trim(),"suggested_assignee_open_id",assignee,"question",question);
        db.update("UPDATE feishu_task_drafts SET status='ready',proposal=?::jsonb,updated_at=now() WHERE document_id=?",json.encode(saved),document);
        return Map.of("document_id",document,"revision",proposal.revision(),"status","ready");
    }
    @Transactional
    public Map<String,Object> failInternal(String document,int revision) {
        db.update("UPDATE feishu_task_drafts SET status='needs_review',updated_at=now() WHERE document_id=? AND revision=? AND status='running'",document,revision);
        return Map.of("document_id",document,"status","needs_review");
    }
    @Scheduled(fixedDelay=60000)
    public void recoverStale() {
        db.update("UPDATE feishu_task_drafts SET status='needs_review',updated_at=now() WHERE status='running' AND updated_at<now()-interval '5 minutes'");
    }
}
