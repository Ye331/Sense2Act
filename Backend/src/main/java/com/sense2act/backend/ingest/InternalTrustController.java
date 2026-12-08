package com.sense2act.backend.ingest;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.TrustAssessmentService;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

/** Only the server-side reviewer can register located evidence and checks. */
@RestController
@RequestMapping("/api/v1/internal/trust")
public class InternalTrustController {
    private final TrustAssessmentService service;
    public InternalTrustController(TrustAssessmentService service) { this.service = service; }

    @PostMapping("/evidences")
    public ApiResponse<Map<String,Object>> evidence(@RequestBody TrustAssessmentService.EvidencePost body) {
        return ApiResponse.ok(service.registerEvidence(body));
    }
    @PostMapping("/checks")
    public ApiResponse<Map<String,Object>> check(@RequestBody TrustAssessmentService.CheckPost body) {
        return ApiResponse.ok(service.registerCheck(body));
    }
    @PostMapping("/claims")
    public ApiResponse<Map<String,Object>> claim(@RequestBody TrustAssessmentService.ClaimPost body) {
        return ApiResponse.ok(service.registerClaim(body));
    }
}
