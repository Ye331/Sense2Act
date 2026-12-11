package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.execution.BusinessDocumentService;
import org.springframework.web.bind.annotation.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.http.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

@RestController
public class BusinessDocumentController {
    private final BusinessDocumentService service;
    public BusinessDocumentController(BusinessDocumentService service) {this.service=service;}
    @GetMapping("/api/v1/business-documents/authorized/{execution}")
    public Object preview(@AuthenticationPrincipal Jwt jwt,@PathVariable String execution) {return ApiResponse.ok(service.preview(jwt.getSubject(),execution));}
    @PostMapping("/api/v1/business-documents/authorized/{execution}")
    public Object save(@AuthenticationPrincipal Jwt jwt,@PathVariable String execution) {return ApiResponse.ok(service.save(jwt.getSubject(),execution));}
    @GetMapping("/api/v1/business-documents/{id}")
    public Object detail(@AuthenticationPrincipal Jwt jwt,@PathVariable String id,@RequestParam(required=false) Integer version) {return ApiResponse.ok(service.detail(jwt.getSubject(),id,version));}
    @GetMapping("/api/v1/business-documents/{id}/versions")
    public Object versions(@AuthenticationPrincipal Jwt jwt,@PathVariable String id) {return ApiResponse.ok(service.versions(jwt.getSubject(),id));}
    @GetMapping("/api/v1/business-documents/{id}/export")
    public ResponseEntity<byte[]> export(@AuthenticationPrincipal Jwt jwt,@PathVariable String id,@RequestParam(required=false) Integer version) {
        var saved=service.detail(jwt.getSubject(),id,version);
        return ResponseEntity.ok().contentType(MediaType.parseMediaType("text/markdown;charset=UTF-8"))
            .header(HttpHeaders.CONTENT_DISPOSITION,"attachment; filename=\""+id+"-v"+saved.get("version")+".md\"").body(service.markdown(jwt.getSubject(),id,version).getBytes(StandardCharsets.UTF_8));
    }
    @GetMapping("/api/v1/internal/agent-executions/{execution}/documents")
    public Object find(@PathVariable String execution) {return ApiResponse.ok(service.findInternal(execution));}
    @GetMapping("/api/v1/internal/business-documents/queued")
    public Object queuedLocal() {return ApiResponse.ok(service.queuedLocal());}
    @GetMapping("/api/v1/internal/business-documents/recoverable")
    public Object recoverableLocal() {return ApiResponse.ok(service.recoverableLocal());}
    @PostMapping("/api/v1/internal/agent-executions/{execution}/save-local-document")
    public Object saveLocal(@PathVariable String execution) {return ApiResponse.ok(service.saveInternal(execution));}
    public record Readback(String document_id,String runtime_execution_id) {}
    @PostMapping("/api/v1/internal/agent-executions/{execution}/verify-document")
    public Object verify(@PathVariable String execution,@RequestBody Readback request) {return ApiResponse.ok(service.verify(execution,request.document_id(),request.runtime_execution_id()));}
}
