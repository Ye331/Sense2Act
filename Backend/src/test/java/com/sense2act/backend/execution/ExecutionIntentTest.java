package com.sense2act.backend.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.execution.ExecutionIntentService;
import com.sense2act.backend.domain.report.ReportService;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import java.util.List;
import static org.junit.jupiter.api.Assertions.*;
import java.util.Map;

class ExecutionIntentTest {
    @Test void queueIsScopedBeforeLimitAndRejectsInvalidOwner() {
        String owner = "usr_" + "A".repeat(26);
        var db = new JdbcTemplate() {
            @Override public List<Map<String,Object>> queryForList(String sql, Object... args) {
                assertTrue(sql.contains("status='queued' AND requested_by=?"));
                assertTrue(sql.indexOf("requested_by=?") < sql.indexOf("LIMIT ?"));
                assertEquals(owner, args[0]);
                assertEquals(20, args[1]);
                return List.of();
            }
        };
        var service = new ExecutionIntentService(db,new ObjectMapper(),null,null,null);
        assertEquals(List.of(), service.queued(999, owner));
        assertThrows(BusinessException.class, () -> service.queued(1, ""));
    }
    static class EmptyDatabase extends JdbcTemplate {
        int queries;
        @Override public List<Map<String,Object>> queryForList(String sql, Object... args) {
            assertEquals("other-user", args[0]);
            assertEquals("exe", args[1]);
            assertTrue(sql.contains("requested_by=? AND id=?"));
            queries++;
            return List.of();
        }
        @Override public int update(String sql, Object... args) {
            fail("Rejected request must not write"); return 0;
        }
    }
    @Test void rejectsMissingInstructionBeforeDatabaseWrite() {
        var db = new EmptyDatabase();
        var service = new ExecutionIntentService(db,new ObjectMapper(),null,null,null);
        assertThrows(BusinessException.class, () -> service.create("u","r"," ","key-12345"));
        assertEquals(0, db.queries);
    }
    @Test void foreignOwnerCannotReadOrCancel() {
        var db = new EmptyDatabase();
        var service = new ExecutionIntentService(db,new ObjectMapper(),null,null,null);
        assertThrows(BusinessException.class, () -> service.detail("other-user","exe"));
        assertThrows(BusinessException.class, () -> service.cancel("other-user","exe"));
        assertEquals(2, db.queries);
    }
}
