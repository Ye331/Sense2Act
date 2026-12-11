package com.sense2act.backend.execution;

import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.execution.FeishuTaskExportService;
import com.sense2act.backend.domain.execution.TaskVerificationService;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.util.ReflectionTestUtils;
import java.util.*;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class AgentTaskIntakeBoundaryTest {
    @Test void foreignIntakeCannotAuthorizeExternalTask() {
        var db=mock(JdbcTemplate.class);
        var service=new FeishuTaskExportService(db,mock(TaskVerificationService.class));
        when(db.queryForList(contains("FROM agent_task_intakes"),eq("tin_own"),eq("other_user")))
            .thenReturn(List.of());
        var request=new FeishuTaskExportService.IntakeRequest(1,"hash","Apple 条件核查",
            "请逐项检查设备、账号和地区并记录实际结果。","ou_12345678","");
        assertThrows(BusinessException.class,()->service.authorizeIntake("other_user","tin_own",request));
        verify(db,never()).update(contains("INSERT INTO feishu_task_exports"),any(Object[].class));
    }

    @Test void staleRevisionCannotAuthorizeExternalTask() {
        var db=mock(JdbcTemplate.class);
        var service=new FeishuTaskExportService(db,mock(TaskVerificationService.class));
        ReflectionTestUtils.setField(service,"runMode","interactive");
        when(db.queryForList(contains("FROM agent_task_intakes"),eq("tin_own"),eq("owner")))
            .thenReturn(List.of(Map.of("report_id","rep_real","revision",2,"source_hash","hash","status","ready")));
        when(db.queryForObject(contains("name='feishu_local'"),eq(Boolean.class))).thenReturn(true);
        var request=new FeishuTaskExportService.IntakeRequest(1,"hash","Apple 条件核查",
            "请逐项检查设备、账号和地区并记录实际结果。","ou_12345678","");
        assertThrows(BusinessException.class,()->service.authorizeIntake("owner","tin_own",request));
        verify(db,never()).update(contains("INSERT INTO feishu_task_exports"),any(Object[].class));
    }
}
