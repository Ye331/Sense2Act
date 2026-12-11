package com.sense2act.backend.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.execution.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class FeishuTaskDraftTest {
    @Test void oldVersionDraftIsNotOfferedForNewDocumentVersion() {
        var db=mock(JdbcTemplate.class);
        var exports=mock(FeishuTaskExportService.class);
        var service=new FeishuTaskDraftService(db,new TaskVerificationService(db,new ObjectMapper(),null),exports);
        when(exports.preview("owner","doc")).thenReturn(Map.of("proposal",Map.of("document_hash","new"),"export",Map.of()));
        when(db.queryForList(contains("FROM feishu_task_drafts WHERE document_id=? AND owner_id=?"),eq("doc"),eq("owner")))
            .thenReturn(List.of(Map.of("document_id","doc","revision",1,"instruction","旧要求","document_hash","old","status","ready")));
        assertEquals(Map.of(),service.preview("owner","doc").get("draft"));
    }
    @Test void draftRequiresVerifiedOwnerDocumentAndOnlineWorkers() {
        var db=mock(JdbcTemplate.class);
        var exports=mock(FeishuTaskExportService.class);
        var service=new FeishuTaskDraftService(db,new TaskVerificationService(db,new ObjectMapper(),null),exports);
        when(exports.preview("owner","doc")).thenThrow(BusinessException.notFound("missing"));
        assertThrows(BusinessException.class,()->service.request("owner","doc",new FeishuTaskDraftService.Request("请安排飞书任务",false)));
        verify(db,never()).update(anyString(),any(Object[].class));
    }

    @Test void modelCannotInventAssigneeOrCompleteWrongRevision() {
        var db=mock(JdbcTemplate.class);
        var exports=mock(FeishuTaskExportService.class);
        var service=new FeishuTaskDraftService(db,new TaskVerificationService(db,new ObjectMapper(),null),exports);
        when(exports.assigneeChoices()).thenReturn(List.of(Map.of("name","本人","open_id","ou_12345678")));
        when(db.queryForList(contains("FROM feishu_task_drafts WHERE document_id=? FOR UPDATE"),eq("doc")))
            .thenReturn(List.of(Map.of("revision",2,"status","running")));
        var foreign=new FeishuTaskDraftService.Proposal(2,List.of("Apple 试用条件核查"),
            "请依据说明文档逐项核查地区、账号、设备和版本；未知条件保持待核。","ou_99999999","");
        assertThrows(BusinessException.class,()->service.completeInternal("doc",foreign));
        var old=new FeishuTaskDraftService.Proposal(1,foreign.summary_options(),foreign.description(),"ou_12345678","");
        assertThrows(BusinessException.class,()->service.completeInternal("doc",old));
        var leaked=new FeishuTaskDraftService.Proposal(2,foreign.summary_options(),foreign.description(),"ou_12345678","请联系 ou_12345678 确认");
        assertThrows(BusinessException.class,()->service.completeInternal("doc",leaked));
        verify(db,never()).update(anyString(),any(Object[].class));
        var valid=new FeishuTaskDraftService.Proposal(2,foreign.summary_options(),foreign.description(),"ou_12345678","");
        assertEquals("ready",service.completeInternal("doc",valid).get("status"));
    }
}
