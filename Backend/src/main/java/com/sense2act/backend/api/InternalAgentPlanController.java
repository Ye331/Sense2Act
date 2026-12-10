package com.sense2act.backend.api;

import com.fasterxml.jackson.databind.JsonNode;
import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.AgentPlanService;
import org.springframework.web.bind.annotation.*;
import java.util.*;

@RestController
@RequestMapping("/api/v1/internal/agent-plans")
public class InternalAgentPlanController {
    private final AgentPlanService service;
    public InternalAgentPlanController(AgentPlanService service) {this.service=service;}
    public record ToolRequest(int revision,String tool,JsonNode arguments,JsonNode plan,String runtime_execution_id) {}
    public record Failure(int revision,String code) {}
    @PostMapping("/claim")
    public ApiResponse<List<Map<String,Object>>> claim() {return ApiResponse.ok(service.claim());}
    @PostMapping("/recover-stale")
    public ApiResponse<Map<String,Object>> recoverStale() {return ApiResponse.ok(Map.of("recovered",service.recoverStale()));}
    @GetMapping("/{id}/context")
    public ApiResponse<Map<String,Object>> context(@PathVariable String id) {return ApiResponse.ok(service.workerContext(id));}
    @PostMapping("/{id}/tool")
    public ApiResponse<Map<String,Object>> tool(@PathVariable String id,@RequestBody ToolRequest body) {
        return ApiResponse.ok(service.tool(id,body.revision(),body.tool(),body.arguments(),body.plan(),body.runtime_execution_id()));
    }
    @PostMapping("/{id}/fail")
    public ApiResponse<Map<String,Object>> fail(@PathVariable String id,@RequestBody Failure body) {
        service.fail(id,body.revision(),Objects.toString(body.code(),"unknown"));return ApiResponse.ok(Map.of("recorded",true));
    }
}
