package com.sense2act.backend.api;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.transaction.annotation.Transactional;
import java.util.*;

@RestController
public class DemoReadinessController {
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final String runMode;
    public DemoReadinessController(JdbcTemplate db,ObjectMapper json,@Value("${SENSE2ACT_RUN_MODE:cloud}") String runMode) { this.db=db;this.json=json;this.runMode=runMode; }
    @GetMapping("/api/v1/demo/readiness")
    public ApiResponse<?> readiness(@AuthenticationPrincipal Jwt jwt) {
        boolean localPlannerOnline=Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM process_heartbeats WHERE name='planning_local' AND updated_at>now()-interval '45 seconds')",Boolean.class));
        boolean localDocumentOnline=Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM process_heartbeats WHERE name='document_local' AND updated_at>now()-interval '45 seconds')",Boolean.class));
        return ApiResponse.ok(Map.of("run_mode",runMode,"planning_available",runMode.equals("cloud") || (runMode.equals("interactive") && localPlannerOnline),"document_worker_online",localDocumentOnline,
            "workers",db.queryForList("SELECT state,updated_at,(updated_at>now()-interval '45 seconds') AS online FROM execution_workers WHERE owner_id=?",jwt.getSubject()),
            "media_workers",db.queryForList("SELECT name,updated_at,(updated_at>now()-interval '45 seconds') AS online FROM process_heartbeats WHERE name='media_review'"),
            "tasks",db.queryForList("SELECT id,status,last_error,updated_at FROM agent_executions WHERE requested_by=? AND status IN ('queued','running','waiting_user') ORDER BY updated_at DESC LIMIT 12",jwt.getSubject()),
            "cases",db.queryForList("SELECT r.id,r.investigation_id,r.title,(SELECT count(*) FROM trust_checks t WHERE t.report_id=r.id) AS checks FROM reports r WHERE r.status='published' ORDER BY r.created_at DESC LIMIT 30")));
    }
    public record Heartbeat(String owner_id,String state) {}
    @PostMapping("/api/v1/agent-executions/{id}/recover-interrupted")
    @Transactional
    public ApiResponse<?> recover(@PathVariable String id,@AuthenticationPrincipal Jwt jwt) {
        int changed=db.update("UPDATE agent_executions SET status='waiting_user',last_error='执行器失联，结果未知；请先查看关联事项，再决定是否重新授权。',updated_at=now() WHERE id=? AND requested_by=? AND status='running' AND updated_at<now()-interval '10 minutes' AND NOT EXISTS(SELECT 1 FROM execution_workers w WHERE w.owner_id=requested_by AND w.updated_at>now()-interval '45 seconds' AND w.state IN ('idle','executing'))",id,jwt.getSubject());
        if(changed!=1) throw BusinessException.conflict("任务尚在执行、执行器仍在线或任务不属于当前用户，不能恢复");
        db.update("INSERT INTO execution_events(execution_id,seq,phase,summary) SELECT ?,COALESCE(MAX(seq),0)+1,'needs_review','用户将失联任务转入待复核；未重放网页操作' FROM execution_events WHERE execution_id=?",id,id);
        return ApiResponse.ok(Map.of("status","waiting_user"));
    }
    @PostMapping("/api/v1/internal/media-worker/heartbeat")
    public ApiResponse<?> mediaHeartbeat() {
        db.update("INSERT INTO process_heartbeats(name) VALUES ('media_review') ON CONFLICT(name) DO UPDATE SET updated_at=now()");
        return ApiResponse.ok(Map.of("received",true));
    }
    @PostMapping("/api/v1/internal/planning-worker/heartbeat")
    public ApiResponse<?> planningHeartbeat() {
        db.update("INSERT INTO process_heartbeats(name) VALUES ('planning_local') ON CONFLICT(name) DO UPDATE SET updated_at=now()");
        return ApiResponse.ok(Map.of("received",true));
    }
    @PostMapping("/api/v1/internal/document-worker/heartbeat")
    public ApiResponse<?> documentHeartbeat() {
        db.update("INSERT INTO process_heartbeats(name) VALUES ('document_local') ON CONFLICT(name) DO UPDATE SET updated_at=now()");
        return ApiResponse.ok(Map.of("received",true));
    }
    @PostMapping("/api/v1/internal/feishu-task-worker/heartbeat")
    public ApiResponse<?> feishuTaskHeartbeat() {
        db.update("INSERT INTO process_heartbeats(name) VALUES ('feishu_local') ON CONFLICT(name) DO UPDATE SET updated_at=now()");
        return ApiResponse.ok(Map.of("received",true));
    }
    @PostMapping("/api/v1/internal/feishu-draft-worker/heartbeat")
    public ApiResponse<?> feishuDraftHeartbeat() {
        db.update("INSERT INTO process_heartbeats(name) VALUES ('feishu_draft_local') ON CONFLICT(name) DO UPDATE SET updated_at=now()");
        return ApiResponse.ok(Map.of("received",true));
    }
    @PostMapping("/api/v1/internal/task-intake-worker/heartbeat")
    public ApiResponse<?> taskIntakeHeartbeat() {
        db.update("INSERT INTO process_heartbeats(name) VALUES ('task_intake_local') ON CONFLICT(name) DO UPDATE SET updated_at=now()");
        return ApiResponse.ok(Map.of("received",true));
    }
    @PostMapping("/api/v1/internal/execution-workers/heartbeat")
    public ApiResponse<?> heartbeat(@RequestBody Heartbeat request) {
        if(!Set.of("idle","executing","needs_review","stopped").contains(request.state())) throw BusinessException.badRequest("执行器状态非法");
        db.update("INSERT INTO execution_workers(owner_id,state) VALUES (?,?) ON CONFLICT(owner_id) DO UPDATE SET state=EXCLUDED.state,updated_at=now()",request.owner_id(),request.state());
        return ApiResponse.ok(Map.of("received",true));
    }
    @GetMapping("/api/v1/reports/{report}/media-reviews")
    public ApiResponse<?> media(@PathVariable String report) {
        return ApiResponse.ok(db.queryForList("SELECT id,title,result::text AS result_json,created_at FROM media_reviews WHERE report_id=? ORDER BY created_at DESC",report));
    }
    public record MediaPost(String report_id,String title,Map<String,Object> result) {}
    @PostMapping("/api/v1/internal/media-reviews")
    public ApiResponse<?> register(@RequestBody MediaPost request) throws Exception {
        if(request.title()==null || request.title().isBlank() || request.title().length()>200 || request.result()==null
            || !"reference_media_comparison.v1".equals(request.result().get("schema_version"))
            || !"not_checked".equals(request.result().get("deepfake_detection"))) throw BusinessException.badRequest("需要有效且如实标注的媒体核验结果");
        String result=json.writeValueAsString(request.result());
        if(result.length()>200000) throw BusinessException.badRequest("核验记录过大");
        String id=IdGen.next("med");
        db.update("INSERT INTO media_reviews(id,report_id,title,result) VALUES (?,?,?,?::jsonb)",id,request.report_id(),request.title(),result);
        return ApiResponse.ok(Map.of("id",id));
    }
}
