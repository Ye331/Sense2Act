package com.sense2act.backend.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.domain.execution.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class TaskSourceMaterialsTest {
    @Test void fullCollectedConditionsRemainReadableWithoutDuplicateLocatorText() {
        var db=mock(JdbcTemplate.class);var trust=mock(TrustAssessmentService.class);
        var service=new TaskVerificationService(db,new ObjectMapper(),trust);
        var material=new LinkedHashMap<String,Object>();
        material.put("id","e1");material.put("source_url","https://example.com/conditions");
        material.put("excerpt","short prefix");material.put("collected_text","short prefix\nCounterevidence after the stored excerpt boundary.");
        material.put("document_metadata","{\"lineage_root\":\"same_publisher\",\"located_excerpts\":[{\"start_line\":1,\"end_line\":3,\"text\":\"Repeated source body\"}]}");
        when(db.queryForList(contains("FROM evidences"),eq("report"))).thenReturn(List.of(material));
        when(db.queryForMap(anyString(),eq("report"))).thenReturn(Map.of("id","report"));
        var result=service.source("report");
        var evidence=(Map<?,?>)((List<?>)result.get("evidences")).getFirst();
        assertTrue(evidence.get("excerpt").toString().contains("Counterevidence"));
        var locator=service.parse(evidence.get("locator_json").toString());
        assertEquals(3,locator.path("located_excerpts").get(0).path("end_line").asInt());
        assertFalse(locator.path("located_excerpts").get(0).has("text"));
        assertEquals("not_inferred_from_registration",evidence.get("verification_status"));
    }
}
