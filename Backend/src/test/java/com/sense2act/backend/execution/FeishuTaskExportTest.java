package com.sense2act.backend.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.execution.FeishuTaskExportService;
import com.sense2act.backend.domain.execution.TaskVerificationService;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.util.ReflectionTestUtils;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class FeishuTaskExportTest {
    private static final String DOCUMENT="bdc_test", OWNER="owner", GUID="c214e3d5-11aa-4a6b-8e2f-02c80a2cd166";

    @Test void foreignDocumentCannotBeAuthorized() {
        var db=mock(JdbcTemplate.class);
        var service=new FeishuTaskExportService(db,new TaskVerificationService(db,new ObjectMapper(),null));
        assertThrows(BusinessException.class,()->service.preview(OWNER,DOCUMENT));
        verify(db,never()).update(anyString(),any(Object[].class));
    }

    @Test void absentWorkerCannotQueueExternalWrite() {
        var db=mock(JdbcTemplate.class);
        var service=new FeishuTaskExportService(db,new TaskVerificationService(db,new ObjectMapper(),null));
        ReflectionTestUtils.setField(service,"runMode","interactive");
        when(db.queryForList(contains("FROM business_documents d"),eq(DOCUMENT),eq(OWNER)))
            .thenReturn(List.of(Map.of("id",DOCUMENT,"content_hash","hash","content_json","{}")));
        when(db.queryForObject(contains("feishu_local"),eq(Boolean.class))).thenReturn(false);
        var request=new FeishuTaskExportService.Request("hash","跟进任务标题","至少三十个字符的任务说明正文，用于明确本次授权边界和需要执行的实际核查步骤。","ou_12345678","");
        assertThrows(BusinessException.class,()->service.authorize(OWNER,DOCUMENT,request));
        verify(db,never()).update(anyString(),any(Object[].class));
    }

    @Test void readbackMustMatchEveryAuthorizedField() {
        var db=mock(JdbcTemplate.class);
        var verifier=new TaskVerificationService(db,new ObjectMapper(),null);
        var service=new FeishuTaskExportService(db,verifier);
        ReflectionTestUtils.setField(service,"runMode","interactive");
        var grant=Map.of("summary","核查 Apple 试用条件","description","依据说明文档核查地区、账号、设备和版本条件。",
            "assignee_open_id","ou_12345678","tasklist_guid","list_12345678");
        when(db.queryForList(contains("FROM feishu_task_exports WHERE id=? FOR UPDATE"),eq("fex_test")))
            .thenReturn(List.of(Map.of("status","running","task_guid",GUID,"authorization_json",verifier.encode(grant))));
        var wrong=new FeishuTaskExportService.Readback(GUID,"核查 Apple 试用条件","被替换的正文","ou_12345678","list_12345678");
        assertThrows(BusinessException.class,()->service.verifyInternal("fex_test",wrong));
        verify(db,never()).update(anyString(),any(Object[].class));
        var exact=new FeishuTaskExportService.Readback(GUID,"核查 Apple 试用条件","依据说明文档核查地区、账号、设备和版本条件。","ou_12345678","list_12345678");
        assertEquals("verified",service.verifyInternal("fex_test",exact).get("status"));
        verify(db).update(contains("SET status='verified'"),anyString(),eq("fex_test"));
    }
}
