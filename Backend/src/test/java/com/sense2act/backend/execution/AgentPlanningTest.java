package com.sense2act.backend.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.execution.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import java.time.Instant;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class AgentPlanningTest {
    private final ObjectMapper json=new ObjectMapper();
    private final TrustAssessmentService trust=mock(TrustAssessmentService.class);
    private final TaskVerificationService service=spy(new TaskVerificationService(mock(JdbcTemplate.class),json,trust));
    private JsonNode node(String text) throws Exception {return json.readTree(text);}
    private void evidenceSource() {
        var evidence=Map.<String,Object>of("id","ev-original","excerpt","Original statement about historical release.",
            "lineage_root","one-publisher","source_url","https://example.com/original","locator_json","{\"kind\":\"web\",\"selector\":\"main\"}","retrieved_at","2026-12-09");
        doReturn(Map.of("evidences",List.of(evidence),"claims",List.of(),"media",List.of(),"source_hash","hash"))
            .when(service).source("report");
    }
    private JsonNode request(String purpose,String quote) throws Exception {
        return node("{\"purpose\":\""+purpose+"\",\"claim_text\":\"record the historical statement\",\"scope\":{\"time\":\"historical\"},\"evidence_ids\":[\"ev-original\"],\"claim_ids\":[],\"media_ids\":[],\"quotes\":[{\"evidence_id\":\"ev-original\",\"text\":\""+quote+"\"}]}");
    }
    @Test void historicalQuoteDoesNotProveCurrentAvailability() throws Exception {
        evidenceSource();
        assertEquals("eligible",service.evaluate("report",request("source_record","Original statement")).get("decision"));
        assertEquals("unknown",service.evaluate("report",request("current_availability","Original statement")).get("decision"));
    }
    @Test void inventedQuoteAndForeignReferenceAreRejected() throws Exception {
        evidenceSource();
        assertThrows(BusinessException.class,()->service.evaluate("report",request("source_record","Invented statement")));
        var foreign=request("source_record","Original statement").deepCopy();
        ((com.fasterxml.jackson.databind.node.ObjectNode)foreign).putArray("evidence_ids").add("foreign-evidence");
        assertThrows(BusinessException.class,()->service.evaluate("report",foreign));
    }
    @Test void knownRefutationCannotBeOverwrittenByHistoricalPurpose() throws Exception {
        evidenceSource();var source=new LinkedHashMap<>(service.source("report"));
        source.put("claims",List.of(Map.of("id","claim","text","Unsupported inference","scope_json","{}","intended_use","test","action_type","internal_follow_up")));
        doReturn(source).when(service).source("report");
        when(trust.assess("report","test","internal_follow_up",Map.of())).thenReturn(Map.of("decision","condition_not_met"));
        var req=request("source_record","Original statement");((com.fasterxml.jackson.databind.node.ObjectNode)req).putArray("claim_ids").add("claim");
        assertEquals("condition_not_met",service.evaluate("report",req).get("decision"));
    }
    @Test void mediaDifferenceChangesActionButDoesNotClaimProfessionalDetection() throws Exception {
        evidenceSource();var source=new LinkedHashMap<>(service.source("report"));
        source.put("media",List.of(Map.of("id","media-diff","decision","difference_found")));
        doReturn(source).when(service).source("report");
        var req=request("reference_consistency","Original statement");var object=(com.fasterxml.jackson.databind.node.ObjectNode)req;
        object.putArray("media_ids").add("media-diff");
        assertThrows(BusinessException.class,()->service.evaluate("report",req));
        object.putArray("evidence_ids");object.putArray("claim_ids");object.putArray("quotes");
        var result=json.valueToTree(service.evaluate("report",req));
        assertEquals("condition_not_met",result.path("decision").asText());
        assertEquals("not_checked",result.path("dimensions").path("content_authenticity").path("status").asText());
    }
    @Test void digestSurvivesJsonObjectOrderChanges() throws Exception {
        assertEquals(service.hash(node("{\"a\":1,\"b\":{\"x\":2,\"y\":3}}")),service.hash(node("{\"b\":{\"y\":3,\"x\":2},\"a\":1}")));
        assertNotEquals(service.hash(Map.of("evidence","old")),service.hash(Map.of("evidence","new")));
    }
    @Test void followupKeepsOriginalEvidenceAndRejectsUnrelatedReferences() throws Exception {
        evidenceSource();
        var extra=Map.<String,Object>of("id","ev-followup","excerpt","Additional current source statement.","lineage_root","second-source","source_url","https://example.com/followup","locator_json","{}","retrieved_at","2026-12-09");
        doReturn(Map.of("report",Map.of("id","followup"),"evidences",List.of(extra),"claims",List.of(),"checks",List.of(),"media",List.of(),"source_hash","extra"))
            .when(service).source("followup");
        var original=new LinkedHashMap<>(service.source("report"));original.put("checks",List.of());
        doReturn(original).when(service).source("report");
        var combined=service.taskSource("report","followup");
        assertEquals(2,((List<?>)combined.get("evidences")).size());
        assertEquals("eligible",service.evaluateTask("report","followup",request("source_record","Original statement")).get("decision"));
        var invalid=request("source_record","Original statement");
        ((com.fasterxml.jackson.databind.node.ObjectNode)invalid).putArray("evidence_ids").add("unrelated");
        assertThrows(BusinessException.class,()->service.evaluateTask("report","followup",invalid));
    }
    @Test void oldChangedAndExpiredGrantsFailClosed() throws Exception {
        var b=node("{\"revision\":2,\"source_hash\":\"s\",\"assessment_version\":\"v\",\"expires_at\":\"2026-12-09T01:00:00Z\"}");
        Instant now=Instant.parse("2026-12-09T00:00:00Z");
        assertTrue(PlanExecutionGuard.versionValid(b,2,"s",now));
        assertFalse(PlanExecutionGuard.versionValid(b,1,"s",now));
        assertFalse(PlanExecutionGuard.versionValid(b,2,"changed",now));
        assertFalse(PlanExecutionGuard.versionValid(b,2,"s",now.plusSeconds(3600)));
        assertFalse(PlanExecutionGuard.versionValid(node("{}"),2,"s",now));
    }
}
