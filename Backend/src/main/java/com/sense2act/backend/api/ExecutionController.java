package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.ExecutionIntentService;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import java.util.*;

@RestController
@RequestMapping("/api/v1/agent-executions")
public class ExecutionController {
    private final ExecutionIntentService service;
    public ExecutionController(ExecutionIntentService service) { this.service = service; }
    public record CreateRequest(String report_id, String instruction, String idempotency_key) {}
    @PostMapping("/investigate-then-act")
    public ApiResponse<Map<String,Object>> investigateThenAct(@AuthenticationPrincipal Jwt jwt,
            @RequestBody ExecutionIntentService.InvestigateThenAct body) {
        return ApiResponse.ok(service.createAfterInvestigation(jwt.getSubject(), body));
    }
    @PostMapping
    public ApiResponse<Map<String,Object>> create(@AuthenticationPrincipal Jwt jwt, @RequestBody CreateRequest body) {
        return ApiResponse.ok(service.create(jwt.getSubject(),body.report_id(),body.instruction(),body.idempotency_key()));
    }
    @GetMapping
    public ApiResponse<List<Map<String,Object>>> list(@AuthenticationPrincipal Jwt jwt,
            @RequestParam(required = false) String report_id,
            @RequestParam(required = false) String investigation_id,
            @RequestParam(defaultValue = "") String query,
            @RequestParam(defaultValue = "all") String status,
            @RequestParam(defaultValue = "0") int page) {
        if (report_id != null) return ApiResponse.ok(service.listPage(jwt.getSubject(), report_id,query,status,page));
        if (investigation_id != null) return ApiResponse.ok(service.listByInvestigation(jwt.getSubject(), investigation_id));
        throw com.sense2act.backend.common.BusinessException.badRequest("需要 report_id 或 investigation_id");
    }
    @GetMapping("/{id}")
    public ApiResponse<Map<String,Object>> detail(@AuthenticationPrincipal Jwt jwt, @PathVariable String id) {
        return ApiResponse.ok(service.detail(jwt.getSubject(),id));
    }
    @GetMapping("/{id}/events")
    public ApiResponse<List<Map<String,Object>>> events(@AuthenticationPrincipal Jwt jwt, @PathVariable String id) {
        return ApiResponse.ok(service.events(jwt.getSubject(),id));
    }
    @GetMapping("/{id}/artifacts")
    public ApiResponse<List<Map<String,Object>>> artifacts(@AuthenticationPrincipal Jwt jwt, @PathVariable String id) {
        return ApiResponse.ok(service.artifacts(jwt.getSubject(), id));
    }
    @PostMapping("/{id}/authorize-work-item")
    public ApiResponse<Map<String,Object>> authorizeWorkItem(@AuthenticationPrincipal Jwt jwt, @PathVariable String id,
                                                              @RequestBody ExecutionIntentService.WorkItemGrant grant) {
        return ApiResponse.ok(service.authorizeWorkItem(jwt.getSubject(), id, grant));
    }
    @PostMapping("/{id}/cancel")
    public ApiResponse<Map<String,Object>> cancel(@AuthenticationPrincipal Jwt jwt, @PathVariable String id) {
        return ApiResponse.ok(service.cancel(jwt.getSubject(),id));
    }
}
