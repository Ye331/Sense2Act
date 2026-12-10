package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.investigation.InvestigationService;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.transaction.annotation.Transactional;
import java.time.Instant;
import java.util.*;
import java.util.regex.Pattern;

@Service
public class AgentPlanService {
    private static final Pattern LANGUAGE_REQUEST=Pattern.compile("用(?:英文|英语|中文|汉语)(?:写|撰写|表达|输出|生成)?|(?:改成|改为|翻译成|转换成|以)(?:英文|英语|中文|汉语)|(?:write|respond|draft|rewrite|translate|output|answer)\\s+(?:it\\s+)?in\\s+(?:english|chinese)|\\bin\\s+(?:english|chinese)\\b",Pattern.CASE_INSENSITIVE);
    private final JdbcTemplate db;private final ObjectMapper json;private final TaskVerificationService verifier;
    private final ExecutionIntentService executions;private final InvestigationService investigations;
    public AgentPlanService(JdbcTemplate db,ObjectMapper json,TaskVerificationService verifier,
                            ExecutionIntentService executions,InvestigationService investigations) {
        this.db=db;this.json=json;this.verifier=verifier;this.executions=executions;this.investigations=investigations;
    }
    private String encode(Object value) {return verifier.encode(value);}
    private JsonNode parse(Object value) {return verifier.parse(value.toString());}
    private void require(boolean value,String message) {if(!value)throw BusinessException.conflict(message);}
    private Map<String,Object> row(String id,boolean lock) {
        var rows=db.queryForList("SELECT p.*,e.requested_by,e.report_id,e.instruction,e.status AS execution_status,e.root_execution_id,e.parent_document_id,e.base_document_version,e.base_document_hash FROM agent_plans p JOIN agent_executions e ON e.id=p.execution_id WHERE p.execution_id=?"+(lock?" FOR UPDATE OF p,e":""),id);
        if(rows.isEmpty())throw BusinessException.notFound("任务计划不存在");return rows.getFirst();
    }
    private String effectiveReport(Map<String,Object> p) {return Objects.toString(p.get("followup_report_id"),p.get("report_id").toString());}
    static String requestedLanguage(String instruction) {
        String result="";
        var matches=LANGUAGE_REQUEST.matcher(Objects.toString(instruction,""));
        while(matches.find()) {
            String request=matches.group().toLowerCase(Locale.ROOT);
            result=request.contains("英文") || request.contains("英语") || request.contains("english")?"en":"zh";
        }
        return result;
    }
    String outputLanguage(Map<String,Object> p) {
        String instruction=Objects.toString(p.get("instruction"),"");
        String currentRequest=instruction;
        if(p.get("parent_document_id")!=null && instruction.contains("\n本轮修改要求："))
            currentRequest=instruction.substring(instruction.lastIndexOf("\n本轮修改要求：")+"\n本轮修改要求：".length());
        String preference=requestedLanguage(currentRequest);
        var additions=db.queryForList("SELECT content FROM agent_task_messages WHERE execution_id=? ORDER BY id",p.get("execution_id"));
        for(var addition:additions) {
            String update=requestedLanguage(Objects.toString(addition.get("content"),""));
            if(!update.isBlank())preference=update;
        }
        if(!preference.isBlank())return preference;
        if(p.get("parent_document_id")!=null) {
            var old=db.queryForList("SELECT content->>'output_language' AS output_language FROM business_document_versions WHERE document_id=? AND version=?",p.get("parent_document_id"),p.get("base_document_version"));
            if(!old.isEmpty()) {
                String savedLanguage=Objects.toString(old.getFirst().get("output_language"),"");
                if(Set.of("en","zh").contains(savedLanguage))return savedLanguage;
            }
        }
        preference=requestedLanguage(instruction);
        return preference.isBlank()?"zh":preference;
    }
    public List<Map<String,Object>> messages(String user,String id) {
        executions.detail(user,id);
        return db.queryForList("SELECT id,revision,content,created_at FROM agent_task_messages WHERE execution_id=? ORDER BY id",id);
    }
    @Transactional
    public Map<String,Object> supplement(String user,String id,String content,String key) {
        executions.detail(user,id);
        require(content!=null && !content.isBlank() && content.length()<=4000,"补充要求需要 1–4000 字");
        require(key!=null && key.matches("[A-Za-z0-9_-]{8,80}"),"需要有效请求编号");
        var task=db.queryForMap("SELECT status FROM agent_executions WHERE id=? AND requested_by=? FOR UPDATE",id,user);
        if(Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM agent_task_messages WHERE execution_id=? AND request_key=?)",Boolean.class,id,key)))return get(user,id);
        require("waiting_user".equals(task.get("status")),"执行中或已完成任务不能修改，请另建关联任务");
        var prior=db.queryForList("SELECT state,revision FROM agent_plans WHERE execution_id=?",id);
        require(prior.isEmpty() || !Set.of("queued","running","waiting_investigation").contains(prior.getFirst().get("state")),"请等待当前规划结束后补充要求");
        if(!prior.isEmpty())archive(id,((Number)prior.getFirst().get("revision")).intValue());
        var next=request(user,id,false);
        int revision=((Number)next.get("revision")).intValue();
        db.update("INSERT INTO agent_task_messages(execution_id,user_id,revision,content,request_key) VALUES (?,?,?,?,?)",id,user,revision,content.strip(),key);
        db.update("UPDATE agent_executions SET authorization_snapshot='{}'::jsonb,updated_at=now() WHERE id=?",id);
        event(id,revision,"requirements_added",Map.of("summary","补充要求已保存，将重新读取材料、核验并起草","content",content.strip()));
        return get(user,id);
    }
    public void event(String id,int revision,String phase,Object payload) {
        db.update("INSERT INTO agent_plan_events(execution_id,revision,phase,payload) VALUES (?,?,?,?::jsonb)",id,revision,phase,encode(payload));
    }
    public String sourceHash(Map<String,Object> p) {
        var source=new LinkedHashMap<String,Object>();
        source.put("original",verifier.sourceHash(p.get("report_id").toString()));source.put("effective",verifier.sourceHash(effectiveReport(p)));
        if(p.get("parent_document_id")!=null)source.put("base_document_hash",p.get("base_document_hash"));
        return verifier.hash(source);
    }
    public String hashRequest(String root,String document,int version,String content) {
        return verifier.hash(Map.of("root",root,"document",document,"version",version,"content",content));
    }
    @Transactional
    public Map<String,Object> request(String user,String id,boolean followup) {
        var task=executions.detail(user,id);require("waiting_user".equals(task.get("status")),"只有待授权任务可规划");
        require(!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM business_documents WHERE execution_id=?)",Boolean.class,id)),"已保存说明文档，请先复核产物；继续办理需另建任务");
        var locked=db.queryForMap("SELECT status FROM agent_executions WHERE id=? AND requested_by=? FOR UPDATE",id,user);
        require("waiting_user".equals(locked.get("status")),"任务已停止或开始执行");
        var prior=db.queryForList("SELECT state,revision FROM agent_plans WHERE execution_id=? FOR UPDATE",id);
        if(!prior.isEmpty() && Set.of("queued","running","waiting_investigation").contains(prior.getFirst().get("state")))return get(user,id);
        Long attempts=db.queryForObject("SELECT count(*) FROM agent_plan_events WHERE execution_id=? AND phase='planning_requested'",Long.class,id);
        require(attempts==null || attempts<4,"已达到自动规划预算；仍可编辑已有草稿并重新核验，或另建明确目标的任务");
        db.update("INSERT INTO agent_plans(execution_id,binding) VALUES (?,?::jsonb) ON CONFLICT(execution_id) DO UPDATE SET state='queued',revision=agent_plans.revision+1,tool_count=0,source_hash=NULL,plan='{}',requirements='{}',assessment='{}',draft='{}',binding=EXCLUDED.binding,error=NULL,updated_at=now()",id,encode(Map.of("allow_followup",followup)));
        var p=row(id,false);event(id,((Number)p.get("revision")).intValue(),"planning_requested",Map.of("summary","目标已提交，等待规划；未授权业务写入"));return get(user,id);
    }
    public Map<String,Object> get(String user,String id) {
        executions.detail(user,id);
        var found=db.queryForList("SELECT execution_id FROM agent_plans WHERE execution_id=?",id);if(found.isEmpty())return Map.of("state","not_requested");
        var p=row(id,false);var result=new LinkedHashMap<String,Object>();
        for(String field:List.of("state","revision","tool_count","error","followup_id","followup_report_id","updated_at"))result.put(field,p.get(field));
        if("cancelled".equals(p.get("execution_status")))result.put("state","cancelled");
        if("approved".equals(p.get("state")) && "waiting_user".equals(p.get("execution_status")))result.put("state","needs_review");
        result.put("can_reauthorize",Set.of("approved","needs_review").contains(p.get("state")) && parse(p.get("binding")).has("grant") && "waiting_user".equals(p.get("execution_status")));
        Long attempts=db.queryForObject("SELECT count(*) FROM agent_plan_events WHERE execution_id=? AND phase='planning_requested'",Long.class,id);
        result.put("remaining_rounds",Math.max(0,4-(attempts==null?0:attempts.intValue())));
        for(String field:List.of("plan","requirements","assessment","draft","binding"))result.put(field,parse(p.get(field)));
        result.put("source_stale",p.get("source_hash")!=null && !p.get("source_hash").equals(sourceHash(p)));
        result.put("events",db.queryForList("SELECT revision,phase,payload::text AS payload_json,created_at FROM agent_plan_events WHERE execution_id=? ORDER BY id",id));return result;
    }
    @Transactional
    public List<Map<String,Object>> claim() {
        var rows=db.queryForList("UPDATE agent_plans SET state='running',updated_at=now() WHERE execution_id=(SELECT p.execution_id FROM agent_plans p JOIN agent_executions e ON e.id=p.execution_id WHERE p.state='queued' AND e.status='waiting_user' ORDER BY p.updated_at FOR UPDATE OF p SKIP LOCKED LIMIT 1) RETURNING execution_id,revision");
        return rows;
    }
    @Transactional
    public int recoverStale() {
        var rows=db.queryForList("SELECT p.execution_id,p.revision FROM agent_plans p JOIN agent_executions e ON e.id=p.execution_id WHERE p.state='running' AND e.status='waiting_user' AND p.updated_at<now()-interval '10 minutes' FOR UPDATE OF p SKIP LOCKED");
        for(var row:rows) {
            String id=row.get("execution_id").toString();int revision=((Number)row.get("revision")).intValue();
            db.update("UPDATE agent_plans SET state='needs_review',error='planning_interrupted',updated_at=now() WHERE execution_id=? AND revision=? AND state='running'",id,revision);
            event(id,revision,"planning_interrupted",Map.of("summary","规划进程中断，旧运行已停止；请检查后重新发起规划"));
        }
        return rows.size();
    }
    public Map<String,Object> workerContext(String id) {
        var p=row(id,false);require("running".equals(p.get("state")) && "waiting_user".equals(p.get("execution_status")),"任务已停止规划");
        var additions=db.queryForList("SELECT content FROM agent_task_messages WHERE execution_id=? ORDER BY id",id);
        String goal=p.get("instruction").toString();
        for(var addition:additions)goal+="\n\n用户补充要求：\n"+addition.get("content");
        var context=new LinkedHashMap<String,Object>();
        context.put("goal",goal);context.put("revision",p.get("revision"));context.put("mode","host_orchestrated");
        context.put("allow_followup",parse(p.get("binding")).path("allow_followup").asBoolean());
        context.put("assignees",db.queryForList("SELECT id,name FROM users WHERE role IN ('admin','analyst') ORDER BY id"));
        context.put("followup_used",p.get("followup_id")!=null);
        context.put("previous_plan",parse(p.get("plan")));context.put("latest_assessment",parse(p.get("assessment")));
        if(p.get("parent_document_id")!=null) {
            var prior=db.queryForMap("SELECT content::text AS content_json,content_hash FROM business_document_versions WHERE document_id=? AND version=? AND readback_status='verified'",p.get("parent_document_id"),p.get("base_document_version"));
            require(Objects.equals(prior.get("content_hash"),p.get("base_document_hash")),"基础文档摘要已变化");
            context.put("previous_document",parse(prior.get("content_json")));
            context.put("base_document_version",p.get("base_document_version"));
            context.put("revision_rule","旧文档是待修改对象，不是新增事实证据。仍需从报告证据重新读取和核验；保留未知边界。");
        }
        var previous=db.queryForList("SELECT (snapshot->'draft')::text AS draft_json FROM agent_plan_versions WHERE execution_id=? AND snapshot->'draft'->>'title' IS NOT NULL ORDER BY revision DESC LIMIT 1",id);
        if(!previous.isEmpty())context.put("previous_draft",parse(previous.getFirst().get("draft_json")));
        context.put("output_language",outputLanguage(p));
        return context;
    }
    @Transactional
    public Map<String,Object> tool(String id,int revision,String name,JsonNode arguments,JsonNode plan,String runtimeId) {
        var p=row(id,true);require("running".equals(p.get("state")) && "waiting_user".equals(p.get("execution_status")),"任务已取消或暂停");
        require(((Number)p.get("revision")).intValue()==revision,"计划版本已变化");
        require(((Number)p.get("tool_count")).intValue()<12,"工具请求预算耗尽");
        require(arguments!=null && arguments.isObject(),"工具参数必须为对象");
        require(runtimeId!=null && runtimeId.matches("[A-Za-z0-9_-]{8,100}"),"缺少实际运行标识");
        db.update("UPDATE agent_plans SET tool_count=tool_count+1,updated_at=now() WHERE execution_id=?",id);
        if(plan!=null && !plan.isNull()) {
            require(plan.isObject() && plan.path("steps").isArray() && plan.path("steps").size()>0 && plan.path("steps").size()<=8 && encode(plan).length()<5000,"计划需要 1–8 个步骤");
            db.update("UPDATE agent_plans SET plan=?::jsonb WHERE execution_id=?",encode(plan),id);
        }
        Map<String,Object> result;
        switch(name) {
            case "get_evidence" -> {
                require(arguments.isEmpty(),"读取证据不接受用户或报告替换参数");
                result=verifier.taskSource(p.get("report_id").toString(),(String)p.get("followup_report_id"));
                db.update("UPDATE agent_plans SET source_hash=? WHERE execution_id=?",sourceHash(p),id);
            }
            case "request_verification" -> {
                require(p.get("source_hash")!=null,"先实际读取证据再请求核验");
                result=verifier.evaluateTask(p.get("report_id").toString(),(String)p.get("followup_report_id"),arguments);
                db.update("UPDATE agent_plans SET requirements=?::jsonb,assessment=?::jsonb,source_hash=? WHERE execution_id=?",encode(arguments),encode(result),sourceHash(p),id);
            }
            case "request_followup" -> {
                require(parse(p.get("assessment")).has("assessment_version"),"补查前必须先核验当前证据缺口");
                require(parse(p.get("binding")).path("allow_followup").asBoolean(),"本任务未允许自动补查");
                require(p.get("followup_id")==null,"每任务最多一次补查");
                require(!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM agent_plan_events WHERE execution_id=? AND phase='request_followup')",Boolean.class,id)),"本任务已请求过一次补查");
                require(arguments.size()==1 && arguments.path("question").isTextual(),"补查仅接收具体问题");
                var origin=db.queryForMap("SELECT COALESCE(i.source_document_id,s.document_id) AS source_document_id,i.request_subject FROM investigations i LEFT JOIN signals s ON s.id=i.signal_id WHERE i.id=(SELECT investigation_id FROM reports WHERE id=?)",p.get("report_id"));
                if(origin.get("source_document_id")==null)result=Map.of("state","unavailable","reason","当前报告没有已授权起始文档，请先选择材料发起调查；保留未知");
                else {
                    var inv=investigations.createUserRequest(p.get("requested_by").toString(),new InvestigationService.UserRequest(Objects.toString(origin.get("request_subject"),"任务定向补查"),arguments.path("question").asText(),"",origin.get("source_document_id").toString()));
                    db.update("UPDATE investigations SET parent_investigation_id=(SELECT investigation_id FROM reports WHERE id=?) WHERE id=?",p.get("report_id"),inv.id());
                    db.update("UPDATE agent_plans SET followup_id=?,state='waiting_investigation',updated_at=now() WHERE execution_id=?",inv.id(),id);
                    result=Map.of("state","waiting_investigation","investigation_id",inv.id());
                }
            }
            case "propose_artifact" -> {
                var assessment=parse(p.get("assessment"));require(assessment.has("assessment_version"),"起草前必须完成实际任务核验");
                require(p.get("source_hash").equals(sourceHash(p)),"核验后材料已变化，请重新规划");
                var draft=validateDraft(arguments,assessment,outputLanguage(p));
                db.update("UPDATE agent_plans SET draft=?::jsonb,state='draft_ready',updated_at=now() WHERE execution_id=?",encode(draft),id);
                archive(id,revision);result=Map.of("state","draft_ready","revision",revision,"draft",draft);
                String root=Objects.toString(p.get("root_execution_id"),id);
                db.update("INSERT INTO agent_conversations(root_execution_id,owner_id,report_id) VALUES (?,?,?) ON CONFLICT(root_execution_id) DO NOTHING",root,p.get("requested_by"),p.get("report_id"));
                String reply="en".equals(outputLanguage(p))?"Revised draft: "+draft.get("title")+". Changes: "+draft.get("change_reason")+". Please review the text, sources, and scope before confirming.":"已起草新版："+draft.get("title")+"。改动："+draft.get("change_reason")+"。请审阅正文、引用和适用范围后确认。";
                db.update("INSERT INTO agent_conversation_messages(root_execution_id,execution_id,role,content,plan_revision) VALUES (?,?,?,?,?)",root,id,"agent",reply,revision);
            }
            default -> throw BusinessException.badRequest("未批准的工具请求");
        }
        event(id,revision,name,Map.of("runtime_execution_id",runtimeId,"arguments",arguments,"result",result));return result;
    }
    private Map<String,Object> validateDraft(JsonNode input,JsonNode assessment,String language) {
        require(input!=null && input.isObject(),"草稿必须为对象");
        var allowed=Set.of("title","body","completion_criteria","assignee_id","mode","change_reason","artifact_type");
        input.fieldNames().forEachRemaining(k->require(allowed.contains(k),"草稿含不支持字段"));
        var draft=new LinkedHashMap<String,Object>();
        String artifactType=input.path("artifact_type").asText("business_record");
        require(Set.of("business_record","business_document").contains(artifactType),"产物类型不支持");
        draft.put("artifact_type",artifactType);
        if(artifactType.equals("business_document")) {
            require(input.path("body").asText().length()>=200 && assessment.path("citations").size()>0,"说明文档需要实质正文及已核验定位的引用");
        }
        for(String field:List.of("title","body","completion_criteria","assignee_id","change_reason")) {
            String text=input.path(field).asText().trim();int limit=field.equals("title")?200:field.equals("body")?8000:2000;
            require(!text.isBlank() && text.length()<=limit,"草稿字段缺失或过长："+field);
            draft.put(field,field.equals("assignee_id")?text:readable(text,assessment,language));
        }
        require(Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM users WHERE id=? AND role IN ('analyst','admin'))",Boolean.class,draft.get("assignee_id"))),"草稿负责人不可用");
        String mode=input.path("mode").asText();require(Set.of("record_source","investigate_gap").contains(mode),"草稿动作不在白名单内");
        if(mode.equals("record_source"))require(assessment.path("decision").asText().equals("eligible"),"原前提未成立，不能生成事实采信事项；请保留未知或提出补核草稿");
        draft.put("mode",mode);draft.put("citations",assessment.path("citations"));draft.put("assessment_version",assessment.path("assessment_version").asText());
        return draft;
    }
    private String readable(String text,JsonNode assessment,String language) {
        if("en".equals(language)) {
            int number=0;
            for(var citation:assessment.path("citations")) {
                String id=citation.path("id").asText();if(!id.isBlank())text=text.replace(id,"Source "+(++number));
            }
            require(!Pattern.compile("\\b(?:tev|tcl|usr|exe|inv|rep|mrv)_[A-Za-z0-9_-]+").matcher(text).find(),"正文包含未绑定的内部引用，请使用来源名称并在核验中关联依据");
            return text.replace("decision=","Verification result: ");
        }
        var labels=Map.ofEntries(Map.entry("source_record","历史资料整理"),Map.entry("record_source","限定用途记录"),
            Map.entry("investigate_gap","补核"),Map.entry("current_availability","当前可用性"),Map.entry("reference_consistency","参考一致性"),
            Map.entry("condition_not_met","原前提不成立"),Map.entry("eligible","适用于所列用途"),Map.entry("unknown","未知"),
            Map.entry("inconclusive","未定"),Map.entry("not_checked","未检查"),Map.entry("supported","支持"),Map.entry("refuted","反驳"));
        for(var entry:labels.entrySet())text=text.replaceAll("\\b"+entry.getKey()+"\\b",entry.getValue());
        int number=0;
        for(var citation:assessment.path("citations")) {
            String id=citation.path("id").asText();if(!id.isBlank())text=text.replace(id,"依据 "+(++number));
        }
        require(!java.util.regex.Pattern.compile("\\b(?:tev|tcl|usr|exe|inv|rep|mrv)_[A-Za-z0-9_-]+").matcher(text).find(),"正文包含未绑定的内部引用，请使用来源名称并在核验中关联依据");
        return text.replace("decision=","核验结论为");
    }
    private void archive(String id,int revision) {
        db.update("INSERT INTO agent_plan_versions(execution_id,revision,snapshot) SELECT execution_id,revision,jsonb_build_object('plan',plan,'requirements',requirements,'assessment',assessment,'draft',draft,'source_hash',source_hash) FROM agent_plans WHERE execution_id=? ON CONFLICT(execution_id,revision) DO NOTHING",id);
    }
    @Transactional
    public Map<String,Object> edit(String user,String id,int revision,JsonNode draft) {
        return edit(user,id,revision,draft,null);
    }
    @Transactional
    public Map<String,Object> edit(String user,String id,int revision,JsonNode draft,JsonNode requirements) {
        executions.detail(user,id);var p=row(id,true);require("waiting_user".equals(p.get("execution_status")) && Set.of("draft_ready","needs_review").contains(p.get("state")),"当前草稿不能修改");
        require(parse(p.get("draft")).has("title") && parse(p.get("requirements")).has("purpose"),"尚未形成可复核草稿，请重新规划");
        require(!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM work_items WHERE execution_id=?)",Boolean.class,id)),"已存在关联事项，请先核对实际产物，不重新生成授权");
        require(((Number)p.get("revision")).intValue()==revision,"草稿已更新，请刷新");
        require(!Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM business_documents WHERE execution_id=?)",Boolean.class,id)),"已保存说明文档，请先复核产物；继续编辑需另建任务");
        var priorRequirements=parse(p.get("requirements"));
        var requested=requirements==null || requirements.isNull()?priorRequirements:requirements;
        require(requested.path("purpose").equals(priorRequirements.path("purpose")),"修改草稿不能暗中改变核验用途；用途变化请重新规划");
        var assessment=verifier.evaluateTask(p.get("report_id").toString(),(String)p.get("followup_report_id"),requested);var checked=validateDraft(draft,json.valueToTree(assessment),outputLanguage(p));
        db.update("UPDATE agent_plans SET revision=revision+1,state='draft_ready',error=NULL,draft=?::jsonb,assessment=?::jsonb,requirements=?::jsonb,source_hash=?,binding=jsonb_build_object('allow_followup',binding->'allow_followup'),updated_at=now() WHERE execution_id=?",encode(checked),encode(assessment),encode(requested),sourceHash(p),id);
        archive(id,revision+1);event(id,revision+1,"draft_edited",Map.of("summary","用户修改后重新检查引用和用途；需要确认新版本"));return get(user,id);
    }
    @Transactional
    public Map<String,Object> approve(String user,String id,int revision,String assessmentVersion,boolean acceptAlternative) {
        executions.detail(user,id);var p=row(id,true);
        boolean reconfirm=Set.of("approved","needs_review").contains(p.get("state")) && parse(p.get("binding")).has("grant");
        require(("draft_ready".equals(p.get("state")) || reconfirm) && "waiting_user".equals(p.get("execution_status")),"当前任务不能授权");
        require(((Number)p.get("revision")).intValue()==revision,"草稿版本已变化");
        var assessment=parse(p.get("assessment"));var draft=parse(p.get("draft"));
        require(assessment.path("assessment_version").asText().equals(assessmentVersion),"核验版本已变化");
        require(p.get("source_hash").equals(sourceHash(p)),"资料发生变化，请重新核验后授权");
        if(draft.path("mode").asText().equals("investigate_gap"))require(acceptAlternative,"请明确确认按补核草稿办理，不代表原前提成立");
        if(draft.path("artifact_type").asText().equals("business_document")) {
            var document=new LinkedHashMap<String,Object>();
            document.put("title",draft.path("title").asText());document.put("body",draft.path("body").asText());
            document.put("citations",assessment.path("citations"));document.put("scope",assessment.path("scope"));
            document.put("assessment",assessment);document.put("plan_revision",revision);document.put("source_hash",p.get("source_hash"));document.put("change_reason",draft.path("change_reason").asText());document.put("output_language",outputLanguage(p));
            var grant=Map.of("action","create_business_document","requested_by",user,"assignee_id",user,"document",document);
            var binding=Map.of("revision",revision,"assessment_version",assessmentVersion,"source_hash",p.get("source_hash"),"grant",grant,"expires_at",Instant.now().plusSeconds(1800).toString());
            db.update("UPDATE agent_plans SET binding=?::jsonb,state='approved',updated_at=now() WHERE execution_id=?",encode(binding),id);
            db.update("UPDATE agent_executions SET authorization_snapshot=?::jsonb,status='queued',last_error=NULL,updated_at=now(),context_snapshot=context_snapshot||jsonb_build_object('task_plan',?::jsonb,'task_verification',?::jsonb,'approved_draft',?::jsonb,'original_decision',?,'decision','eligible') WHERE id=?",encode(grant),encode(parse(p.get("plan"))),encode(assessment),encode(draft),assessment.path("decision").asText(),id);
            event(id,revision,"approved",Map.of("summary","用户确认本版说明文档；正文与引用快照已绑定，等待保存与回读","binding",binding));
            return executions.detail(user,id);
        }
        String decisionLabel=switch(assessment.path("decision").asText()) {case "eligible"->"适用于所列用途";case "condition_not_met"->"原前提不成立，拒绝采信";default->"未知，需继续核对";};
        String purposeLabel=draft.path("mode").asText().equals("investigate_gap")?"内部补核":"限定用途资料记录";
        String renderedBody=draft.path("body").asText()+"\n\n【任务核验】原用途判定："+decisionLabel+"；本事项用途："+purposeLabel+"。专业鉴伪未检查，未知条件不得解释为已证实。\n";
        for(var c:assessment.path("citations")) {
            if(c.path("kind").asText().equals("trust_evidence")) renderedBody+="原始来源："+c.path("url").asText()+"\n";
            else renderedBody+="媒体依据：详见关联报告中的参考比对记录。\n";
        }
        var grant=new ExecutionIntentService.WorkItemGrant(draft.path("title").asText(),renderedBody,draft.path("completion_criteria").asText(),draft.path("assignee_id").asText(),List.of());
        var binding=new LinkedHashMap<String,Object>();binding.put("revision",revision);binding.put("assessment_version",assessmentVersion);binding.put("source_hash",p.get("source_hash"));binding.put("grant",grant);binding.put("expires_at",Instant.now().plusSeconds(1800).toString());binding.put("accepted_alternative",acceptAlternative);
        db.update("UPDATE agent_plans SET binding=?::jsonb,state='granting',updated_at=now() WHERE execution_id=?",encode(binding),id);
        var result=executions.authorizeWorkItem(user,id,grant);
        db.update("UPDATE agent_plans SET state='approved',updated_at=now() WHERE execution_id=?",id);
        db.update("UPDATE agent_executions SET context_snapshot=context_snapshot||jsonb_build_object('task_plan',?::jsonb,'task_verification',?::jsonb,'approved_draft',?::jsonb,'original_decision',?,'decision','eligible') WHERE id=?",encode(parse(p.get("plan"))),encode(assessment),encode(draft),assessment.path("decision").asText(),id);
        event(id,revision,"approved",Map.of("summary","用户确认本版草稿；原用途判定保留，授权仅限本事项","binding",binding));return result;
    }
    @Transactional
    public void fail(String id,int revision,String code) {
        int changed=db.update("UPDATE agent_plans SET state='needs_review',error=?,updated_at=now() WHERE execution_id=? AND revision=? AND state='running'","规划未完成（"+code.replaceAll("[^A-Za-z0-9_]","")+"），未授权或创建业务事项；可查看记录后重新规划。",id,revision);
        if(changed==1)event(id,revision,"planning_failed",Map.of("summary","规划服务失败或超时，保留真实工具记录和未知状态"));
    }
    @Scheduled(fixedDelay=15000)
    @Transactional
    public void maintain() {
        db.update("UPDATE agent_plans SET state='needs_review',error='执行已暂停，请先检查关联事项和执行记录，再决定是否重新规划',updated_at=now() WHERE state='approved' AND execution_id IN (SELECT id FROM agent_executions WHERE status='waiting_user')");
        db.update("UPDATE agent_plans SET state='cancelled',updated_at=now() WHERE state IN ('queued','running','waiting_investigation','draft_ready','needs_review') AND execution_id IN (SELECT id FROM agent_executions WHERE status='cancelled')");
        db.update("UPDATE agent_plans SET state='needs_review',error='规划进程失联或超时，未执行网页操作',updated_at=now() WHERE state='running' AND updated_at<now()-interval '6 minutes'");
        var waiting=db.queryForList("SELECT p.execution_id,p.revision,p.followup_id,i.status FROM agent_plans p JOIN investigations i ON i.id=p.followup_id WHERE p.state='waiting_investigation' AND i.status IN ('completed','failed','stopped')");
        for(var p:waiting) {
            var reports=db.queryForList("SELECT id FROM reports WHERE investigation_id=? AND status='published' ORDER BY created_at DESC LIMIT 1",p.get("followup_id"));
            String report=reports.isEmpty()?null:reports.getFirst().get("id").toString();
            db.update("UPDATE agent_plans SET state='queued',followup_report_id=?,source_hash=NULL,updated_at=now() WHERE execution_id=? AND state='waiting_investigation'",report,p.get("execution_id"));
            event(p.get("execution_id").toString(),((Number)p.get("revision")).intValue(),"followup_finished",Map.of("status",p.get("status"),"report_id",Objects.toString(report,""),"summary","补查已结束；按实际报告继续核验，失败不当作事实成立"));
        }
    }
}
