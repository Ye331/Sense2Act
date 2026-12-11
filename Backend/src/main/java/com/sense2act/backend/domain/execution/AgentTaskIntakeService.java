package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import java.util.*;
import java.util.regex.Pattern;

/** Bounded, durable clarification before a document plan or an external task grant. */
@Service
public class AgentTaskIntakeService {
    private final JdbcTemplate db;
    private final TaskVerificationService json;
    private final FeishuTaskExportService feishu;
    private static final Pattern INTERNAL_ID=Pattern.compile("\\b(?:bdc|fex|exe|rep|inv|ou)_[A-Za-z0-9_-]+\\b");
    public record Start(String report_id,String kind,String instruction,String request_key) {}
    public record Answer(int revision,String text) {}
    public record Completion(int revision,String status,JsonNode proposal) {}
    public record Revision(int revision) {}
    public record Rewrite(int revision,String instruction) {}

    public AgentTaskIntakeService(JdbcTemplate db,TaskVerificationService json,FeishuTaskExportService feishu) {
        this.db=db;this.json=json;this.feishu=feishu;
    }
    private boolean online() {
        return Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM process_heartbeats WHERE name='task_intake_local' AND updated_at>now()-interval '45 seconds')",Boolean.class));
    }
    public boolean available() {return online();}
    private String sourceHash(String report) {
        if(report==null || !report.matches("rep_[A-Z0-9]{20,27}"))throw BusinessException.badRequest("请选择一份调查报告");
        if(!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM reports WHERE id=? AND status='published')",Boolean.class,report)))
            throw BusinessException.notFound("已发布调查报告不存在");
        return json.sourceHash(report);
    }
    private Map<String,Object> row(String id) {
        var rows=db.queryForList("SELECT id,owner_id,report_id,kind,instruction,answers::text AS answers_json,revision,source_hash,status,proposal::text AS proposal_json,prior_proposal::text AS prior_proposal_json,revision_note,created_at,updated_at FROM agent_task_intakes WHERE id=?",id);
        if(rows.isEmpty())throw BusinessException.notFound("任务对话不存在");
        var result=new LinkedHashMap<String,Object>(rows.getFirst());
        result.put("answers",json.parse(result.remove("answers_json").toString()));
        var proposal=result.remove("proposal_json");
        if(proposal!=null)result.put("proposal",json.parse(proposal.toString()));
        var priorProposal=result.remove("prior_proposal_json");
        if(priorProposal!=null)result.put("prior_proposal",json.parse(priorProposal.toString()));
        return result;
    }
    private Map<String,Object> owned(String user,String id) {
        var row=row(id);
        if(!user.equals(row.get("owner_id")))throw BusinessException.notFound("任务对话不存在");
        return row;
    }
    public List<Map<String,Object>> list(String user,String report) {
        sourceHash(report);
        return db.queryForList("SELECT id,kind,instruction,status,revision,created_at FROM agent_task_intakes WHERE owner_id=? AND report_id=? ORDER BY updated_at DESC LIMIT 20",user,report);
    }
    public Map<String,Object> get(String user,String id) {
        var row=owned(user,id);
        row.put("available",online());
        row.put("source_stale",!row.get("source_hash").equals(sourceHash(row.get("report_id").toString())));
        row.put("assignees",feishu.assigneeChoices());
        return row;
    }
    @Transactional
    public Map<String,Object> start(String user,Start request) {
        if(request==null || !Set.of("document","feishu").contains(request.kind()) || request.instruction()==null
                || request.instruction().isBlank() || request.instruction().length()>4000
                || request.request_key()==null || !request.request_key().matches("[A-Za-z0-9_-]{8,100}"))
            throw BusinessException.badRequest("需要任务类型、目标及有效请求编号");
        if(!online())throw BusinessException.conflict("Agent 对话起草服务未就绪");
        if("feishu".equals(request.kind()) && !feishu.ready())throw BusinessException.conflict("飞书任务服务未就绪");
        String source=sourceHash(request.report_id()),id=IdGen.next("tin");
        String fingerprint=json.hash(List.of(request.report_id(),request.kind(),request.instruction().trim()));
        db.update("INSERT INTO agent_task_intakes(id,owner_id,report_id,kind,instruction,source_hash,status,request_key) VALUES (?,?,?,?,?,?,'queued',?) ON CONFLICT(owner_id,request_key) DO NOTHING",
            id,user,request.report_id(),request.kind(),request.instruction().trim(),source,request.request_key());
        var existing=db.queryForMap("SELECT id,report_id,kind,instruction FROM agent_task_intakes WHERE owner_id=? AND request_key=?",user,request.request_key());
        if(!fingerprint.equals(json.hash(List.of(existing.get("report_id"),existing.get("kind"),existing.get("instruction")))))
            throw BusinessException.conflict("同一请求编号对应不同任务");
        return get(user,existing.get("id").toString());
    }
    @Transactional
    public Map<String,Object> answer(String user,String id,Answer answer) {
        var row=owned(user,id);
        if(answer==null || answer.revision()!=((Number)row.get("revision")).intValue() || !"awaiting_input".equals(row.get("status")))
            throw BusinessException.conflict("问题版本已变化，请重新查看");
        String value=Objects.toString(answer.text(),"").trim();
        if(value.length()<2 || value.length()>2000)throw BusinessException.badRequest("请填写 2–2000 字的回答");
        if(!row.get("source_hash").equals(sourceHash(row.get("report_id").toString())))throw BusinessException.conflict("调查材料已变化，请重新开始");
        if(((Number)row.get("revision")).intValue()>=6)throw BusinessException.conflict("追问次数已达上限；请重新描述明确目标");
        var answers=new ArrayList<JsonNode>();
        JsonNode prior=(JsonNode)row.get("answers");prior.forEach(answers::add);
        var item=Map.of("question",((JsonNode)row.get("proposal")).path("question").asText(),"answer",value);
        var saved=new ArrayList<Object>(answers);saved.add(item);
        db.update("UPDATE agent_task_intakes SET answers=?::jsonb,revision=revision+1,status='queued',proposal=NULL,updated_at=now() WHERE id=?",json.encode(saved),id);
        return get(user,id);
    }
    @Transactional
    public Map<String,Object> rewrite(String user,String id,Rewrite request) {
        var row=owned(user,id);
        if(request==null || request.revision()!=((Number)row.get("revision")).intValue() || !"ready".equals(row.get("status")))
            throw BusinessException.conflict("当前草稿已变化或已授权，不能重写");
        String instruction=Objects.toString(request.instruction(),"").trim();
        if(instruction.length()<4 || instruction.length()>1200)throw BusinessException.badRequest("请用 4–1200 字描述修改要求");
        if(((Number)row.get("revision")).intValue()>=6)throw BusinessException.conflict("已达到本轮对话预算，请重新发起明确目标");
        if(!row.get("source_hash").equals(sourceHash(row.get("report_id").toString())))throw BusinessException.conflict("调查材料已变化");
        if("feishu".equals(row.get("kind")) && !feishu.previewIntake(user,id).get("export").equals(Map.of()))
            throw BusinessException.conflict("飞书任务已有授权，不能重写旧草稿");
        int changed=db.update("UPDATE agent_task_intakes SET answers=answers||jsonb_build_array(jsonb_build_object('question','用户草稿修改要求','answer',?)),prior_proposal=proposal,revision_note=?,proposal=NULL,revision=revision+1,status='queued',updated_at=now() WHERE id=? AND revision=? AND status='ready'",instruction,instruction,id,request.revision());
        if(changed!=1)throw BusinessException.conflict("草稿已被另一轮修改，请刷新后再提交");
        return get(user,id);
    }
    public List<Map<String,Object>> nextInternal() {
        return db.queryForList("SELECT id,revision FROM agent_task_intakes WHERE status='queued' ORDER BY updated_at,id LIMIT 1");
    }
    @Transactional
    public Map<String,Object> claimInternal(String id,int revision) {
        var row=db.queryForMap("SELECT id,report_id,kind,instruction,answers::text AS answers_json,prior_proposal::text AS prior_proposal_json,revision_note,revision,source_hash,status FROM agent_task_intakes WHERE id=? FOR UPDATE",id);
        if(!"queued".equals(row.get("status")) || ((Number)row.get("revision")).intValue()!=revision)
            throw BusinessException.conflict("任务对话版本已变化");
        if(!row.get("source_hash").equals(sourceHash(row.get("report_id").toString())))throw BusinessException.conflict("调查材料已变化");
        var report=db.queryForMap("SELECT title,summary FROM reports WHERE id=? AND status='published'",row.get("report_id"));
        var suggestions=db.queryForList("SELECT text FROM action_suggestions WHERE report_id=? ORDER BY created_at,id LIMIT 5",row.get("report_id"));
        db.update("UPDATE agent_task_intakes SET status='running',updated_at=now() WHERE id=?",id);
        var result=new LinkedHashMap<String,Object>();
        result.put("id",id);result.put("revision",revision);result.put("kind",row.get("kind"));
        result.put("instruction",row.get("instruction"));result.put("answers",json.parse(row.get("answers_json").toString()));
        if(row.get("prior_proposal_json")!=null)result.put("previous_proposal",json.parse(row.get("prior_proposal_json").toString()));
        if(row.get("revision_note")!=null)result.put("revision_request",row.get("revision_note"));
        result.put("report_title",report.get("title"));result.put("report_summary",Objects.toString(report.get("summary"),""));
        result.put("report_suggestions",suggestions.stream().map(s->s.get("text")).toList());
        result.put("assignees",feishu.assigneeChoices());
        return result;
    }
    private void userText(String value,int low,int high) {
        if(value==null || value.trim().length()<low || value.trim().length()>high || INTERNAL_ID.matcher(value).find())
            throw BusinessException.badRequest("任务对话草稿内容无效");
    }
    @Transactional
    public Map<String,Object> completeInternal(String id,Completion completion) {
        var row=db.queryForMap("SELECT kind,revision,status FROM agent_task_intakes WHERE id=? FOR UPDATE",id);
        if(completion==null || completion.proposal()==null || !"running".equals(row.get("status")) ||
                ((Number)row.get("revision")).intValue()!=completion.revision())throw BusinessException.conflict("任务对话版本已变化");
        JsonNode p=completion.proposal();String state=completion.status();
        if("awaiting_input".equals(state)) {
            userText(p.path("question").asText(),5,300);
            JsonNode options=p.path("options");
            if(!options.isArray() || options.size()>4)throw BusinessException.badRequest("任务选项无效");
            options.forEach(option->userText(option.asText(),2,180));
        } else if("ready".equals(state)) {
            if("document".equals(row.get("kind")))userText(p.path("refined_instruction").asText(),15,4000);
            else {
                JsonNode titles=p.path("summary_options");
                if(!titles.isArray() || titles.isEmpty() || titles.size()>3)throw BusinessException.badRequest("飞书标题选项无效");
                titles.forEach(title->userText(title.asText(),4,180));
                userText(p.path("description").asText(),30,2800);
                String assignee=p.path("suggested_assignee_open_id").asText();
                if(!assignee.isEmpty() && feishu.assigneeChoices().stream().noneMatch(c->assignee.equals(c.get("open_id"))))
                    throw BusinessException.badRequest("负责人不在候选中");
            }
        } else throw BusinessException.badRequest("任务对话状态无效");
        db.update("UPDATE agent_task_intakes SET status=?,proposal=?::jsonb,updated_at=now() WHERE id=?",state,json.encode(p),id);
        return Map.of("id",id,"status",state,"revision",completion.revision());
    }
    @Transactional
    public Map<String,Object> failInternal(String id,int revision) {
        db.update("UPDATE agent_task_intakes SET status='needs_review',updated_at=now() WHERE id=? AND revision=? AND status IN ('queued','running')",id,revision);
        return Map.of("id",id,"status","needs_review");
    }
    @Scheduled(fixedDelay=60000)
    public void recoverStale() {
        db.update("UPDATE agent_task_intakes SET status='needs_review',updated_at=now() WHERE status='running' AND updated_at<now()-interval '5 minutes'");
    }
}
