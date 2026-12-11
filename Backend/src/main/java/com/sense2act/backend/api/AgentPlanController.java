package com.sense2act.backend.api;

import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.AgentPlanService;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import java.util.Map;

@RestController
@RequestMapping("/api/v1/agent-executions/{id}")
public class AgentPlanController {
    private final AgentPlanService service;
    public AgentPlanController(AgentPlanService service) {this.service=service;}
    public record PlanRequest(boolean allow_followup) {}
    public record DraftRequest(int revision,JsonNode draft,JsonNode requirements) {}
    public record Approval(int revision,String assessment_version,boolean accept_alternative) {}
    public record Message(String content,String request_key) {}
    @GetMapping("/messages")
    public ApiResponse<java.util.List<Map<String,Object>>> messages(@AuthenticationPrincipal Jwt jwt,@PathVariable String id) {
        return ApiResponse.ok(service.messages(jwt.getSubject(),id));
    }
    @PostMapping("/messages")
    public ApiResponse<Map<String,Object>> supplement(@AuthenticationPrincipal Jwt jwt,@PathVariable String id,@RequestBody Message body) {
        return ApiResponse.ok(service.supplement(jwt.getSubject(),id,body.content(),body.request_key()));
    }
    @GetMapping("/plan")
    public ApiResponse<Map<String,Object>> get(@AuthenticationPrincipal Jwt jwt,@PathVariable String id) {
        return ApiResponse.ok(service.get(jwt.getSubject(),id));
    }
    @PostMapping("/plan")
    public ApiResponse<Map<String,Object>> request(@AuthenticationPrincipal Jwt jwt,@PathVariable String id,@RequestBody PlanRequest body) {
        return ApiResponse.ok(service.request(jwt.getSubject(),id,body.allow_followup()));
    }
    @PutMapping("/plan/draft")
    public ApiResponse<Map<String,Object>> edit(@AuthenticationPrincipal Jwt jwt,@PathVariable String id,@RequestBody DraftRequest body) {
        return ApiResponse.ok(service.edit(jwt.getSubject(),id,body.revision(),body.draft(),body.requirements()));
    }
    @PostMapping("/approve-plan")
    public ApiResponse<Map<String,Object>> approve(@AuthenticationPrincipal Jwt jwt,@PathVariable String id,@RequestBody Approval body) {
        return ApiResponse.ok(service.approve(jwt.getSubject(),id,body.revision(),body.assessment_version(),body.accept_alternative()));
    }
}
