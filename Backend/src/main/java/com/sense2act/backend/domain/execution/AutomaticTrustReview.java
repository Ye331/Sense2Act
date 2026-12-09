package com.sense2act.backend.domain.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import java.net.URI;
import java.util.*;

/** Registers a conservative review baseline for newly published report claims.
 * Source linkage is not independent corroboration or forensic validation. */
@Service
public class AutomaticTrustReview {
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final TransactionTemplate transaction;
    public AutomaticTrustReview(JdbcTemplate db, ObjectMapper json, TransactionTemplate transaction) {
        this.db=db; this.json=json; this.transaction=transaction;
    }
    private String encode(Object value) {
        try { return json.writeValueAsString(value); } catch(Exception e) { throw new IllegalStateException(e); }
    }
    @Scheduled(fixedDelay=15000, initialDelay=10000)
    public void scan() {
        for(var row : db.queryForList("SELECT c.id FROM claims c JOIN reports r ON r.id=c.report_id WHERE r.status='published' AND NOT EXISTS(SELECT 1 FROM trust_claims t WHERE t.id='tcl_auto_'||c.id) ORDER BY r.created_at DESC LIMIT 25"))
            transaction.executeWithoutResult(status -> review(row.get("id").toString()));
    }
    public void review(String claimId) {
        var rows=db.queryForList("SELECT c.*,r.investigation_id FROM claims c JOIN reports r ON r.id=c.report_id WHERE c.id=? AND r.status='published'",claimId);
        if(rows.isEmpty()) return;
        var claim=rows.getFirst();
        String report=claim.get("report_id").toString(), investigation=claim.get("investigation_id").toString();
        String scope=encode(Map.of("report_id",report,"time","报告形成时","region","unknown","account","unknown"));
        String id="tcl_auto_"+claimId;
        int inserted=db.update("INSERT INTO trust_claims(id,report_id,text,intended_use,action_type,scope,origin) VALUES (?,?,?,'核对报告依据','internal_review',?::jsonb,'automatic_review') ON CONFLICT DO NOTHING",id,report,claim.get("text"),scope);
        if(inserted==0) return;
        var refs=new ArrayList<String>();
        for(var evidence : db.queryForList("SELECT e.* FROM evidence_links l JOIN evidences e ON e.id=l.evidence_id WHERE l.claim_id=? AND e.investigation_id=? ORDER BY e.id LIMIT 20",claimId,investigation)) {
            String url=Objects.toString(evidence.get("url"),""), excerpt=Objects.toString(evidence.get("excerpt"),"");
            URI uri;
            try { uri=URI.create(url); } catch(Exception ignored) { continue; }
            if(!"https".equals(uri.getScheme()) || uri.getHost()==null || excerpt.isBlank()) continue;
            String evidenceId="tev_auto_"+evidence.get("id");
            db.update("INSERT INTO trust_evidences(id,investigation_id,source_url,source_role,lineage_root,locator,excerpt,source_sha256,retrieved_at) VALUES (?,?,?,'investigation_source',?,?::jsonb,?,?,?) ON CONFLICT DO NOTHING",
                evidenceId,investigation,url,uri.getHost(),encode(Map.of("kind","web","selector","调查证据摘录 / "+evidence.get("id"))),excerpt,evidence.get("content_hash"),evidence.get("fetched_at"));
            refs.add(evidenceId);
        }
        Map<String,String> reasons=new LinkedHashMap<>();
        reasons.put("content_authenticity","专业鉴伪未接入；来源链接与摘要不能证明媒体内容真实。");
        reasons.put("factual_accuracy","已关联调查报告声明；尚未进行独立事实复核，不能仅凭报告置信度采信。");
        reasons.put("context_consistency","仅绑定本报告形成时的用途；当前地区、账号与版本条件尚未核实。");
        reasons.put("source_reliability",refs.isEmpty()?"没有可定位的 HTTPS 来源摘录。":"已找到 "+refs.size()+" 条来源摘录；同域名不代表独立来源，发布者身份与独立性尚需核对。");
        reasons.put("evidence_sufficiency",refs.isEmpty()?"当前缺少可定位依据，不能支持执行前提。":"已有来源定位，是否足以支持具体任务仍需复核；自动登记不授予动作权限。");
        for(var entry:reasons.entrySet()) db.update("INSERT INTO trust_checks(id,report_id,trust_claim_id,dimension,status,method,reason,evidence_ids,intended_use,action_type,scope,checked_at,specialist_validated) VALUES (?,?,?,?,?,'automatic_linkage_review_v1',?,?::jsonb,'核对报告依据','internal_review',?::jsonb,now(),false) ON CONFLICT DO NOTHING",
            "tch_auto_"+claimId+"_"+entry.getKey(),report,id,entry.getKey(),entry.getKey().equals("content_authenticity")?"not_checked":"inconclusive",entry.getValue(),encode(refs),scope);
    }
}
