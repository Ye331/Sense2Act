package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.FeishuTaskExportService;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import java.util.*;

@RestController
public class FeishuTaskExportController {
    private final FeishuTaskExportService service;
    public FeishuTaskExportController(FeishuTaskExportService service) {this.service=service;}

    @GetMapping("/api/v1/business-documents/{document}/feishu-task")
    public Object preview(@AuthenticationPrincipal Jwt jwt,@PathVariable String document) {
        return ApiResponse.ok(service.preview(jwt.getSubject(),document));
    }
    @GetMapping("/api/v1/business-documents/{document}/feishu-task-history")
    public Object history(@AuthenticationPrincipal Jwt jwt,@PathVariable String document) {
        return ApiResponse.ok(service.history(jwt.getSubject(),document));
    }
    @PostMapping("/api/v1/business-documents/{document}/feishu-task")
    public Object authorize(@AuthenticationPrincipal Jwt jwt,@PathVariable String document,
                            @RequestBody FeishuTaskExportService.Request request) {
        return ApiResponse.ok(service.authorize(jwt.getSubject(),document,request));
    }
    @GetMapping("/api/v1/task-intakes/{intake}/feishu-task")
    public Object intakePreview(@AuthenticationPrincipal Jwt jwt,@PathVariable String intake) {
        return ApiResponse.ok(service.previewIntake(jwt.getSubject(),intake));
    }
    @PostMapping("/api/v1/task-intakes/{intake}/feishu-task")
    public Object intakeAuthorize(@AuthenticationPrincipal Jwt jwt,@PathVariable String intake,
                                  @RequestBody FeishuTaskExportService.IntakeRequest request) {
        return ApiResponse.ok(service.authorizeIntake(jwt.getSubject(),intake,request));
    }
    @GetMapping("/api/v1/internal/feishu-task-exports/next")
    public Object next() {return ApiResponse.ok(service.nextInternal());}
    @PostMapping("/api/v1/internal/feishu-task-exports/{id}/claim")
    public Object claim(@PathVariable String id) {return ApiResponse.ok(service.claimInternal(id));}
    @PostMapping("/api/v1/internal/feishu-task-exports/{id}/receipt")
    public Object receipt(@PathVariable String id,@RequestBody FeishuTaskExportService.Receipt body) {
        return ApiResponse.ok(service.receiptInternal(id,body));
    }
    @PostMapping("/api/v1/internal/feishu-task-exports/{id}/verify")
    public Object verify(@PathVariable String id,@RequestBody FeishuTaskExportService.Readback body) {
        return ApiResponse.ok(service.verifyInternal(id,body));
    }
    @PostMapping("/api/v1/internal/feishu-task-exports/{id}/needs-review")
    public Object needsReview(@PathVariable String id,@RequestBody FeishuTaskExportService.Failure body) {
        return ApiResponse.ok(service.needsReviewInternal(id,body));
    }
}
