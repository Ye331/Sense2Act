package com.sense2act.backend.domain.execution;

import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.startsWith;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class AgentPlanLanguageTest {
    @Test
    void latestExplicitLanguageInstructionWins() {
        assertEquals("en", AgentPlanService.requestedLanguage("依据报告写说明书。\n本轮修改要求：用英语写"));
        assertEquals("zh", AgentPlanService.requestedLanguage("Write in English. Then 改成中文。"));
        assertEquals("en", AgentPlanService.requestedLanguage("Please rewrite it in English."));
        assertEquals("", AgentPlanService.requestedLanguage("核查英语地区账号设置"));
    }

    @Test
    void savedEnglishVersionRemainsEnglishUntilCurrentUserChangesIt() {
        var db=mock(JdbcTemplate.class);
        var service=new AgentPlanService(db,null,null,null,null);
        var task=new HashMap<String,Object>();
        task.put("execution_id","exe_test");
        task.put("parent_document_id","doc_test");
        task.put("base_document_version",2);
        task.put("instruction","原目标：用中文写。\n本轮修改要求：缩短结论。");
        when(db.queryForList(startsWith("SELECT content FROM agent_task_messages"),eq("exe_test"))).thenReturn(List.of());
        when(db.queryForList(startsWith("SELECT content->>'output_language'"),eq("doc_test"),eq(2)))
            .thenReturn(List.of(Map.of("output_language","en")));
        assertEquals("en",service.outputLanguage(task));
        task.put("instruction","原目标：用中文写。\n本轮修改要求：请用英语写。");
        assertEquals("en",service.outputLanguage(task));
        when(db.queryForList(startsWith("SELECT content FROM agent_task_messages"),eq("exe_test")))
            .thenReturn(List.of(Map.of("content","现在改为中文")));
        assertEquals("zh",service.outputLanguage(task));
    }
}
