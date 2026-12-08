package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.workitem.WorkItemService;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/v1/work-items")
public class WorkItemController {
    private final WorkItemService service;
    public WorkItemController(WorkItemService service) { this.service = service; }
    @PostMapping
    public ApiResponse<Map<String,Object>> create(@AuthenticationPrincipal Jwt jwt, @RequestBody WorkItemService.Draft draft) {
        return ApiResponse.ok(service.create(jwt.getSubject(), draft));
    }
    @GetMapping
    public ApiResponse<List<Map<String,Object>>> list(@AuthenticationPrincipal Jwt jwt) {
        return ApiResponse.ok(service.list(jwt.getSubject()));
    }
    @GetMapping("/{id}")
    public ApiResponse<Map<String,Object>> detail(@AuthenticationPrincipal Jwt jwt, @PathVariable String id) {
        return ApiResponse.ok(service.detail(jwt.getSubject(), id));
    }
    @GetMapping("/{id}/responses")
    public ApiResponse<List<Map<String,Object>>> responses(@AuthenticationPrincipal Jwt jwt, @PathVariable String id) {
        return ApiResponse.ok(service.responses(jwt.getSubject(), id));
    }
    @PostMapping("/{id}/start")
    public ApiResponse<Map<String,Object>> start(@AuthenticationPrincipal Jwt jwt, @PathVariable String id) {
        return ApiResponse.ok(service.start(jwt.getSubject(), id));
    }
    public record ResponseBody(String body) {}
    @PostMapping("/{id}/responses")
    public ApiResponse<Map<String,Object>> respond(@AuthenticationPrincipal Jwt jwt, @PathVariable String id, @RequestBody ResponseBody body) {
        return ApiResponse.ok(service.respond(jwt.getSubject(), id, body.body()));
    }
    @PostMapping("/{id}/complete")
    public ApiResponse<Map<String,Object>> complete(@AuthenticationPrincipal Jwt jwt, @PathVariable String id) {
        return ApiResponse.ok(service.complete(jwt.getSubject(), id));
    }
}
