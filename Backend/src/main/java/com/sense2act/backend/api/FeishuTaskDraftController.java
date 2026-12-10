package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.FeishuTaskDraftService;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import java.util.*;

@RestController
public class FeishuTaskDraftController {
    private final FeishuTaskDraftService service;
    public FeishuTaskDraftController(FeishuTaskDraftService service) {this.service=service;}
    @GetMapping("/api/v1/business-documents/{document}/feishu-task-draft")
    public Object preview(@AuthenticationPrincipal Jwt jwt,@PathVariable String document) {
        return ApiResponse.ok(service.preview(jwt.getSubject(),document));
    }
    @PostMapping("/api/v1/business-documents/{document}/feishu-task-draft")
    public Object request(@AuthenticationPrincipal Jwt jwt,@PathVariable String document,@RequestBody FeishuTaskDraftService.Request body) {
        return ApiResponse.ok(service.request(jwt.getSubject(),document,body));
    }
    @GetMapping("/api/v1/internal/feishu-task-drafts/next")
    public Object next() {return ApiResponse.ok(service.nextInternal());}
    public record Revision(int revision) {}
    @PostMapping("/api/v1/internal/feishu-task-drafts/{document}/claim")
    public Object claim(@PathVariable String document,@RequestBody Revision body) {return ApiResponse.ok(service.claimInternal(document,body.revision()));}
    @PostMapping("/api/v1/internal/feishu-task-drafts/{document}/complete")
    public Object complete(@PathVariable String document,@RequestBody FeishuTaskDraftService.Proposal body) {return ApiResponse.ok(service.completeInternal(document,body));}
    @PostMapping("/api/v1/internal/feishu-task-drafts/{document}/needs-review")
    public Object fail(@PathVariable String document,@RequestBody Revision body) {return ApiResponse.ok(service.failInternal(document,body.revision()));}
}
