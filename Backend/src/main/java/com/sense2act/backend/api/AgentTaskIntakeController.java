package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.AgentTaskIntakeService;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;

@RestController
public class AgentTaskIntakeController {
    private final AgentTaskIntakeService service;
    public AgentTaskIntakeController(AgentTaskIntakeService service) {this.service=service;}

    @GetMapping("/api/v1/task-intakes")
    public Object list(@AuthenticationPrincipal Jwt jwt,@RequestParam("report_id") String report) {
        return ApiResponse.ok(service.list(jwt.getSubject(),report));
    }
    @PostMapping("/api/v1/task-intakes")
    public Object start(@AuthenticationPrincipal Jwt jwt,@RequestBody AgentTaskIntakeService.Start body) {
        return ApiResponse.ok(service.start(jwt.getSubject(),body));
    }
    @GetMapping("/api/v1/task-intakes/{id}")
    public Object get(@AuthenticationPrincipal Jwt jwt,@PathVariable String id) {
        return ApiResponse.ok(service.get(jwt.getSubject(),id));
    }
    @PostMapping("/api/v1/task-intakes/{id}/answer")
    public Object answer(@AuthenticationPrincipal Jwt jwt,@PathVariable String id,@RequestBody AgentTaskIntakeService.Answer body) {
        return ApiResponse.ok(service.answer(jwt.getSubject(),id,body));
    }
    @PostMapping("/api/v1/task-intakes/{id}/rewrite")
    public Object rewrite(@AuthenticationPrincipal Jwt jwt,@PathVariable String id,@RequestBody AgentTaskIntakeService.Rewrite body) {
        return ApiResponse.ok(service.rewrite(jwt.getSubject(),id,body));
    }
    @GetMapping("/api/v1/internal/task-intakes/next")
    public Object next() {return ApiResponse.ok(service.nextInternal());}
    @PostMapping("/api/v1/internal/task-intakes/{id}/claim")
    public Object claim(@PathVariable String id,@RequestBody AgentTaskIntakeService.Revision body) {
        return ApiResponse.ok(service.claimInternal(id,body.revision()));
    }
    @PostMapping("/api/v1/internal/task-intakes/{id}/complete")
    public Object complete(@PathVariable String id,@RequestBody AgentTaskIntakeService.Completion body) {
        return ApiResponse.ok(service.completeInternal(id,body));
    }
    @PostMapping("/api/v1/internal/task-intakes/{id}/needs-review")
    public Object fail(@PathVariable String id,@RequestBody AgentTaskIntakeService.Revision body) {
        return ApiResponse.ok(service.failInternal(id,body.revision()));
    }
}
