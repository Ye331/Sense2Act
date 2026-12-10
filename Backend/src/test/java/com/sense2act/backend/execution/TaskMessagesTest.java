package com.sense2act.backend.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.execution.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class TaskMessagesTest {
    @Test void supplementaryRequirementInvalidatesGrantAndUsesNewRevision() {
        var db=mock(JdbcTemplate.class); var executions=mock(ExecutionIntentService.class);
        var service=spy(new AgentPlanService(db,new ObjectMapper(),null,executions,null));
        when(db.queryForMap(anyString(),eq("task"),eq("owner"))).thenReturn(Map.of("status","waiting_user"));
        when(db.queryForList(anyString(),eq("task"))).thenReturn(List.of(Map.of("state","draft_ready","revision",1)));
        doReturn(Map.of("revision",2)).when(service).request("owner","task",false);
        doReturn(Map.of("revision",2)).when(service).get("owner","task");
        doNothing().when(service).event(anyString(),anyInt(),anyString(),any());
        var result=service.supplement("owner","task","Keep current availability unknown","request-123");
        assertEquals(2,result.get("revision"));
        verify(db).update(contains("INSERT INTO agent_task_messages"),eq("task"),eq("owner"),eq(2),eq("Keep current availability unknown"),eq("request-123"));
        verify(db).update(contains("authorization_snapshot='{}'"),eq("task"));
        verify(service).request("owner","task",false);
    }
    @Test void queuedExecutionCannotBeRevised() {
        var db=mock(JdbcTemplate.class); var executions=mock(ExecutionIntentService.class);
        when(db.queryForMap(anyString(),eq("task"),eq("owner"))).thenReturn(Map.of("status","queued"));
        var service=new AgentPlanService(db,new ObjectMapper(),null,executions,null);
        assertThrows(BusinessException.class,()->service.supplement("owner","task","New goal","request-456"));
        verify(db,never()).update(anyString(),any(Object[].class));
    }
}
