package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.sense2act.backend.common.BusinessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.*;

/** Task-specific checks over actual registered sources, not model-assigned verdicts. */
@Service
public class TaskVerificationService {
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final TrustAssessmentService trust;
    public TaskVerificationService(JdbcTemplate db,ObjectMapper json,TrustAssessmentService trust) {
        this.db=db;this.json=json;this.trust=trust;
    }
    public String encode(Object value) {
        try { return json.writeValueAsString(value); } catch(Exception e) { throw new IllegalStateException(e); }
    }
    public JsonNode parse(String value) {
        try { return json.readTree(value); } catch(Exception e) { throw new IllegalStateException(e); }
    }
    public String hash(Object value) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(encode(canonical(json.valueToTree(value))).getBytes(StandardCharsets.UTF_8))); }
        catch(Exception e) { throw new IllegalStateException(e); }
    }
    private JsonNode canonical(JsonNode value) {
        if(value.isObject()) {
            var result=json.createObjectNode();var keys=new TreeSet<String>();value.fieldNames().forEachRemaining(keys::add);
            for(String key:keys)result.set(key,canonical(value.get(key)));return result;
        }
        if(value.isArray()) {var result=json.createArrayNode();value.forEach(item->result.add(canonical(item)));return result;}
        return value;
    }
    public Map<String,Object> source(String report) {
        var evidence=new ArrayList<>(trust.evidences(report));
        // A collected source is readable even if no claim has yet been proven
        // from it. Do not require a positive trust check to expose counterevidence.
        for (var item : db.queryForList("SELECT e.id,e.url AS source_url,e.excerpt,e.content_hash AS source_sha256,e.fetched_at AS retrieved_at,e.published_at,d.raw::text AS document_metadata,d.content_text AS collected_text FROM evidences e JOIN reports r ON r.investigation_id=e.investigation_id LEFT JOIN documents d ON d.id=e.doc_id WHERE r.id=? ORDER BY e.id", report)) {
            String url=Objects.toString(item.get("source_url"),"");
            java.net.URI uri;
            try { uri=java.net.URI.create(url); } catch(Exception ignored) { continue; }
            if (!Set.of("http","https").contains(Objects.toString(uri.getScheme(),"")) || uri.getHost()==null) continue;
            var metadata=parse(Objects.toString(item.remove("document_metadata"),"{}"));
            var collected=item.remove("collected_text");
            if(collected!=null && !collected.toString().isBlank())item.put("excerpt",collected.toString());
            item.put("id","iev_"+item.get("id"));
            item.put("source_role",metadata.path("source_role").asText("investigation_source"));
            item.put("lineage_root",metadata.path("lineage_root").asText(uri.getHost()));
            var locators=json.createArrayNode();
            for(var part:metadata.path("located_excerpts")) {
                var locator=part.deepCopy();if(locator.isObject())((ObjectNode)locator).remove("text");locators.add(locator);
            }
            item.put("locator_json",encode(Map.of("kind","web","selector","已保存采集正文；Snapshot lines 对应采集快照行号","located_excerpts",locators)));
            item.put("source_date_label",metadata.path("source_date_label").asText("unknown"));
            item.put("source_retrieved_at",metadata.path("retrieved_at").asText("unknown"));
            item.put("verification_status","not_inferred_from_registration");
            evidence.add(item);
        }
        var claims=trust.claims(report);
        var media=db.queryForList("SELECT id,title,result::text AS result_json FROM media_reviews WHERE report_id=? ORDER BY id",report);
        var mediaSummary=new ArrayList<Map<String,Object>>();
        for(var row:media) {
            var data=parse(row.get("result_json").toString());
            var summary=new LinkedHashMap<String,Object>(Map.of("id",row.get("id"),"title",row.get("title"),"decision",data.path("decision").asText("unknown"),
                "input_sha256",data.path("candidate_sha256").asText(),"result_hash",hash(data),
                "deepfake_detection","not_checked","usage_conditions",data.path("usage_conditions")));
            for(String key:List.of("frame_differences","audio_differences","candidate_metadata","reference_metadata","uncertainty","scope","sample_kind","controlled_transformation","provenance"))summary.put(key,data.path(key));
            mediaSummary.add(summary);
        }
        var result=new LinkedHashMap<String,Object>();
        result.put("evidences",evidence);result.put("claims",claims);result.put("checks",trust.checks(report));result.put("media",mediaSummary);
        result.put("report",db.queryForMap("SELECT id,title,investigation_id FROM reports WHERE id=?",report));
        result.put("source_hash",hash(result));return result;
    }
    public String sourceHash(String report) { return source(report).get("source_hash").toString(); }
    @SuppressWarnings("unchecked")
    public Map<String,Object> taskSource(String report,String followup) {
        var original=source(report);
        if(followup==null || followup.equals(report))return original;
        var extra=source(followup);var combined=new LinkedHashMap<String,Object>(original);
        for(String key:List.of("evidences","claims","checks","media")) {
            var rows=new ArrayList<Map<String,Object>>();
            for(var pair:List.of(Map.entry(report,original),Map.entry(followup,extra)))
                for(var value:(List<Map<String,Object>>)pair.getValue().get(key)) {
                    var row=new LinkedHashMap<String,Object>(value);row.put("report_id",pair.getKey());rows.add(row);
                }
            combined.put(key,rows);
        }
        combined.put("followup_report",extra.get("report"));combined.remove("source_hash");
        combined.put("source_hash",hash(combined));return combined;
    }
    private static void require(boolean condition,String message) { if(!condition)throw BusinessException.badRequest(message); }
    public List<String> ids(JsonNode node,int maximum) {
        require(node.isArray() && node.size()<=maximum,"引用列表格式或数量不正确");
        var ids=new ArrayList<String>();for(var item:node) { require(item.isTextual() && !item.asText().isBlank(),"引用编号无效");ids.add(item.asText()); }
        require(new HashSet<>(ids).size()==ids.size(),"引用重复");return ids;
    }
    @SuppressWarnings("unchecked")
    public Map<String,Object> evaluate(String report,JsonNode request) {
        return evaluateSources(report,request,source(report));
    }
    public Map<String,Object> evaluateTask(String report,String followup,JsonNode request) {
        return evaluateSources(report,request,taskSource(report,followup));
    }
    @SuppressWarnings("unchecked")
    private Map<String,Object> evaluateSources(String report,JsonNode request,Map<String,Object> sources) {
        require(request.isObject(),"需要核验要求");
        var allowed=Set.of("purpose","claim_text","scope","evidence_ids","claim_ids","media_ids","quotes");
        request.fieldNames().forEachRemaining(key -> require(allowed.contains(key),"核验请求含未知字段"));
        String purpose=request.path("purpose").asText();
        require(Set.of("source_record","current_availability","claim_check","reference_consistency").contains(purpose),"核验用途不支持");
        require(request.path("claim_text").asText().length()>0 && request.path("claim_text").asText().length()<=2000,"需要具体待核问题");
        require(request.path("scope").isObject(),"需要适用范围");
        var evidenceIds=ids(request.path("evidence_ids"),20);var claimIds=ids(request.path("claim_ids"),8);var mediaIds=ids(request.path("media_ids"),3);
        var evidence=(List<Map<String,Object>>)sources.get("evidences");
        var indexed=new HashMap<String,Map<String,Object>>();evidence.forEach(row->indexed.put(row.get("id").toString(),row));
        require(evidenceIds.stream().allMatch(indexed::containsKey),"证据不属于该报告");
        var claims=(List<Map<String,Object>>)sources.get("claims");
        require(claimIds.stream().allMatch(id->claims.stream().anyMatch(c->id.equals(c.get("id")))),"待核声明不属于该报告");
        var media=(List<Map<String,Object>>)sources.get("media");
        require(mediaIds.stream().allMatch(id->media.stream().anyMatch(m->id.equals(m.get("id")))),"媒体记录不属于该报告");
        var quotes=request.path("quotes");require(quotes.isArray() && quotes.size()<=20,"需要摘录列表");
        if(purpose.equals("reference_consistency"))require(evidenceIds.isEmpty() && claimIds.isEmpty() && quotes.isEmpty(),"媒体参考一致性仅绑定目标文件比对记录，不混入报告中的其他声明或字幕");
        for(var q:quotes) {
            String id=q.path("evidence_id").asText(),text=q.path("text").asText();
            require(evidenceIds.contains(id) && text.length()>=8 && text.length()<=2000 && indexed.get(id).get("excerpt").toString().contains(text),"引用原文不存在或不属于选定证据");
        }
        String decision="unknown";
        var reasons=new ArrayList<String>();var linked=new ArrayList<Object>();
        for(String id:claimIds) {
            var c=claims.stream().filter(x->id.equals(x.get("id"))).findFirst().orElseThrow();
            Map<String,Object> scope=json.convertValue(parse(c.get("scope_json").toString()),Map.class);
            var assessed=trust.assess(c.getOrDefault("report_id",report).toString(),c.get("intended_use").toString(),c.get("action_type").toString(),scope);
            linked.add(Map.of("claim",c,"assessment",assessed));
            if("condition_not_met".equals(assessed.get("decision")))decision="condition_not_met";
        }
        if(decision.equals("condition_not_met")) {
            reasons.add("选定待核声明存在反驳检查，原前提不能采信；相关范围见关联检查。记录来源表述须另行限定用途并核验。");
        } else if(purpose.equals("source_record") && !evidenceIds.isEmpty() && quotes.size()>0 && request.path("scope").path("time").asText().equals("historical")) {
            decision="eligible";reasons.add("原文逐字定位成立，仅允许记录来源中已有的历史表述，不验证表述在现实中的全部真实性。");
        } else if(purpose.equals("current_availability")) {
            // Registered historical claims and retrieval dates are never live account/device tests.
            decision="unknown";reasons.add("当前设备、账号、地区和版本需要对应实测或时效性证据；采集时间不替代事件时间。");
        } else if(purpose.equals("reference_consistency") && mediaIds.size()==1) {
            var m=media.stream().filter(x->mediaIds.getFirst().equals(x.get("id"))).findFirst().orElseThrow();
            decision=switch(m.get("decision").toString()) { case "reference_match"->"eligible";case "difference_found"->"condition_not_met";default->"unknown"; };
            reasons.add("仅核对选定文件与参考是否一致，不能解释为专业鉴伪或事实真实性结论。");
        } else if(!decision.equals("condition_not_met")) {
            reasons.add("已核对定位和已有检查；当前命题仍需独立事实复核，模型提出的支持关系不直接成为已证实事实。");
        } else reasons.add("选定待核声明存在已登记的反驳检查，不能将该前提作为事实采信；范围详见关联检查。");
        var roots=new TreeMap<String,List<String>>();
        for(String id:evidenceIds) roots.computeIfAbsent(indexed.get(id).get("lineage_root").toString(),key->new ArrayList<>()).add(id);
        var conditions=new LinkedHashMap<String,String>();
        for(String key:List.of("time","region","account","version"))conditions.put(key,request.path("scope").path(key).asText("unknown"));
        var dimensions=new LinkedHashMap<String,Object>();
        for(String dimension:TrustAssessmentService.DIMENSIONS) {
            String status="inconclusive",reason="仍需针对本次用途复核。";
            if(dimension.equals("content_authenticity")) {status="not_checked";reason="专业媒体鉴伪未接入；参考比对不能替代。";}
            if(dimension.equals("source_reliability"))reason="已定位 "+evidenceIds.size()+" 条记录，按登记谱系归为 "+roots.size()+" 组；独立性与发布者身份不由域名数量证明。";
            if(dimension.equals("context_consistency"))reason="分别保留采集时间和任务范围；未取得的事件/发布时间不从采集时间推断。";
            if(dimension.equals("evidence_sufficiency")) {status=decision.equals("eligible")?"supported":decision.equals("condition_not_met")?"refuted":"inconclusive";reason=String.join(" ",reasons);}
            if(purpose.equals("source_record") && decision.equals("eligible") && dimension.equals("factual_accuracy")) {status="supported";reason="仅支持所引语句确实存在于已登记原文，不扩展到现实效果。";}
            dimensions.put(dimension,Map.of("status",status,"reason",reason,"evidence_ids",evidenceIds));
        }
        var citations=new ArrayList<Map<String,Object>>();
        for(String id:evidenceIds) {var e=indexed.get(id);citations.add(Map.of("kind","trust_evidence","id",id,"url",e.get("source_url"),"locator",parse(e.get("locator_json").toString()),"excerpt",e.get("excerpt"),"retrieved_at",e.get("retrieved_at")));}
        for(String id:mediaIds) {
            var selected=media.stream().filter(m->id.equals(m.get("id"))).findFirst().orElseThrow();
            citations.add(Map.of("kind","media_review","id",id,"report_id",selected.getOrDefault("report_id",report),
                "locator",selected.getOrDefault("scope",Map.of()),"observation",selected,
                "excerpt","媒体记录："+selected.get("title")+"；文件比对结果："+selected.get("decision")+"。仅适用所给片段与参考，不证明事件或陈述真实。"));
        }
        var result=new LinkedHashMap<String,Object>();
        result.put("schema_version","task_verification.v1");result.put("purpose",purpose);result.put("claim_text",request.path("claim_text").asText());
        result.put("decision",decision);result.put("dimensions",dimensions);result.put("scope",conditions);result.put("source_groups",roots);
        result.put("independence_verified",false);result.put("citations",citations);result.put("linked_checks",linked);
        result.put("source_hash",sources.get("source_hash"));result.put("checked_at",Instant.now().toString());
        result.put("uncertainty",List.of("专业鉴伪未检查","来源独立性尚未独立确认","具体账号与设备未实测"));
        result.put("reasons",reasons);result.put("requires_authorization",true);result.put("assessment_version",hash(result));return result;
    }
}
