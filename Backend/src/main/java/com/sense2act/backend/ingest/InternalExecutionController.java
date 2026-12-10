package com.sense2act.backend.ingest;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.ExecutionIntentService;
import org.springframework.web.bind.annotation.*;
import java.util.List;
import java.util.Map;

/** Internal-key-only bridge for the cloud browser worker. */
@RestController
@RequestMapping("/api/v1/internal/agent-executions")
public class InternalExecutionController {
    private final ExecutionIntentService service;
    public InternalExecutionController(ExecutionIntentService service) { this.service = service; }

    @GetMapping
    public ApiResponse<List<Map<String,Object>>> queued(@RequestParam(defaultValue = "10") int limit,
            @RequestParam(required = false) String requested_by) {
        return ApiResponse.ok(service.queued(limit, requested_by));
    }
    @PostMapping("/{id}/start")
    public ApiResponse<Map<String,Object>> start(@PathVariable String id) {
        return ApiResponse.ok(service.startInternal(id));
    }
    @PostMapping("/{id}/start-local-document")
    public ApiResponse<Map<String,Object>> startLocalDocument(@PathVariable String id) {
        return ApiResponse.ok(service.startLocalDocumentInternal(id));
    }
    @GetMapping("/{id}/work-items")
    public ApiResponse<List<Map<String,Object>>> workItems(@PathVariable String id) {
        return ApiResponse.ok(service.workItemsInternal(id));
    }
    public record DeferPost(String reason) {}
    @PostMapping("/{id}/defer")
    public ApiResponse<Map<String,Object>> defer(@PathVariable String id, @RequestBody DeferPost request) {
        return ApiResponse.ok(service.deferInternal(id, request.reason()));
    }
    public record VerifyPost(String work_item_id, String runtime_execution_id, String runtime_version) {}
    @PostMapping("/{id}/verify-work-item")
    public ApiResponse<Map<String,Object>> verify(@PathVariable String id, @RequestBody VerifyPost request) {
        return ApiResponse.ok(service.verifyWorkItemInternal(id, request.work_item_id(),
                request.runtime_execution_id(), request.runtime_version()));
    }
}
