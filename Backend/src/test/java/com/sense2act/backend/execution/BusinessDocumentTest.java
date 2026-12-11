package com.sense2act.backend.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.execution.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class BusinessDocumentTest {
    @Test void ownerScopeAndReadbackMismatchFailBeforeSuccess() {
        var db=mock(JdbcTemplate.class);
        var verifier=new TaskVerificationService(db,new ObjectMapper(),null);
        var service=new BusinessDocumentService(db,verifier,mock(PlanExecutionGuard.class));
        assertThrows(BusinessException.class,()->service.detail("foreign","doc"));
        when(db.queryForList(contains("SELECT requested_by"),eq("task"))).thenReturn(List.of(Map.of("requested_by","owner")));
        var expected=Map.of("title","Expected","body","Bound document","citations",List.of());
        when(db.queryForList(contains("authorization_snapshot"),eq("task"),eq("owner"))).thenReturn(List.of(Map.of("status","running","authorization",verifier.encode(Map.of("action","create_business_document","document",expected)))));
        var actual=Map.of("title","Replaced","body","Other content","citations",List.of());
        when(db.queryForList(contains("business_document_versions"),eq("doc"),eq("owner"))).thenReturn(List.of(Map.of("id","doc","execution_id","task","content_json",verifier.encode(actual),"content_hash",verifier.hash(actual))));
        assertThrows(BusinessException.class,()->service.verify("task","doc","unit-test-runtime"));
        verify(db,never()).update(anyString(),any(Object[].class));
    }
    @Test void saveRequiresRunningAuthorizedTask() {
        var db=mock(JdbcTemplate.class);
        var verifier=new TaskVerificationService(db,new ObjectMapper(),null);
        var guard=mock(PlanExecutionGuard.class);
        var service=new BusinessDocumentService(db,verifier,guard);
        when(db.queryForList(contains("authorization_snapshot"),eq("task"),eq("owner"))).thenReturn(List.of(Map.of("status","queued","authorization",verifier.encode(Map.of("action","create_business_document","document",Map.of("title","Draft"))))));
        assertThrows(BusinessException.class,()->service.save("owner","task"));
        verifyNoInteractions(guard);
        verify(db,never()).update(anyString(),any(Object[].class));
    }
}
