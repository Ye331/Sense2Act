package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.TaskVerificationService;
import org.springframework.web.bind.annotation.*;

@RestController
public class ReportMaterialsController {
    private final TaskVerificationService verifier;
    public ReportMaterialsController(TaskVerificationService verifier) {this.verifier=verifier;}
    @GetMapping("/api/v1/reports/{id}/task-sources")
    public Object sources(@PathVariable String id) {return ApiResponse.ok(verifier.source(id));}
}
