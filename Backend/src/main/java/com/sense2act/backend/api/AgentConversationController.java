package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.AgentConversationService;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import java.util.*;

@RestController
@RequestMapping("/api/v1/agent-executions/{id}/conversation")
public class AgentConversationController {
    private final AgentConversationService service;
    public AgentConversationController(AgentConversationService service) {this.service=service;}
    public record Message(String content,String request_key) {}
    @GetMapping
    public ApiResponse<Map<String,Object>> state(@AuthenticationPrincipal Jwt jwt,@PathVariable String id) {
        return ApiResponse.ok(service.state(jwt.getSubject(),id));
    }
    @GetMapping("/messages")
    public ApiResponse<List<Map<String,Object>>> messages(@AuthenticationPrincipal Jwt jwt,@PathVariable String id) {
        return ApiResponse.ok(service.messages(jwt.getSubject(),id));
    }
    @PostMapping("/messages")
    public ApiResponse<Map<String,Object>> send(@AuthenticationPrincipal Jwt jwt,@PathVariable String id,@RequestBody Message body) {
        return ApiResponse.ok(service.send(jwt.getSubject(),id,body.content(),body.request_key()));
    }
}
