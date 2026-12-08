package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.execution.TrustAssessmentService;
import com.sense2act.backend.domain.report.ReportService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;

/** Report-scoped, authenticated task-trust read APIs. */
@RestController
public class TrustReportController {
    private final ReportService reports;
    private final TrustAssessmentService trust;

    public TrustReportController(ReportService reports, TrustAssessmentService trust) {
        this.reports = reports;
        this.trust = trust;
    }

    @GetMapping("/api/v1/reports/{id}/trust-checks")
    public ApiResponse<List<Map<String,Object>>> checks(@PathVariable String id) {
        reports.detail(id);
        return ApiResponse.ok(trust.checks(id));
    }

    @GetMapping("/api/v1/reports/{id}/trust-evidences")
    public ApiResponse<List<Map<String,Object>>> evidences(@PathVariable String id) {
        reports.detail(id);
        return ApiResponse.ok(trust.evidences(id));
    }

    @GetMapping("/api/v1/reports/{id}/trust-claims")
    public ApiResponse<List<Map<String,Object>>> claims(@PathVariable String id) {
        reports.detail(id);
        return ApiResponse.ok(trust.claims(id));
    }

    public record TrustAssessmentRequest(String intended_use, String action_type, Map<String,Object> scope) {}

    @PostMapping("/api/v1/reports/{id}/trust-assessment")
    public ApiResponse<Map<String,Object>> assess(@PathVariable String id,
                                                   @RequestBody TrustAssessmentRequest request) {
        reports.detail(id);
        if (request == null || request.intended_use() == null || request.intended_use().isBlank()
                || request.action_type() == null || request.action_type().isBlank() || request.scope() == null)
            throw BusinessException.badRequest("需要用途、动作类型和适用范围");
        return ApiResponse.ok(trust.assess(id, request.intended_use(),
                request.action_type(), request.scope()));
    }
}
