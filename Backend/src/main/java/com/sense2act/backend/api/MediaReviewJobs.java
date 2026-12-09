package com.sense2act.backend.api;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.common.IdGen;
import jakarta.servlet.MultipartConfigElement;
import org.springframework.context.annotation.Bean;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import java.util.*;

@RestController
public class MediaReviewJobs {
    private final JdbcTemplate db; private final ObjectMapper json;
    public MediaReviewJobs(JdbcTemplate db,ObjectMapper json) { this.db=db;this.json=json; }
    @Bean
    MultipartConfigElement mediaMultipartConfig() { return new MultipartConfigElement("",10*1024*1024,21*1024*1024,0); }
    @PostMapping("/api/v1/reports/{report}/media-jobs")
    public ApiResponse<?> submit(@PathVariable String report,@AuthenticationPrincipal Jwt jwt,
            @RequestParam MultipartFile candidate,@RequestParam(required=false) MultipartFile reference,
            @RequestParam String title) throws Exception {
        if(title.isBlank() || title.length()>200 || candidate.isEmpty() || candidate.getSize()>10*1024*1024
            || (reference!=null && (reference.isEmpty() || reference.getSize()>10*1024*1024))) throw BusinessException.badRequest("需要标题和不超过 10 MiB 的短视频");
        if(db.queryForObject("SELECT count(*) FROM media_review_jobs WHERE owner_id=? AND state IN ('queued','running')",Integer.class,jwt.getSubject())>=3) throw BusinessException.conflict("最多同时排队三个媒体核验任务");
        String id=IdGen.next("mj");
        db.update("INSERT INTO media_review_jobs(id,owner_id,report_id,title,candidate,reference) VALUES (?,?,?,?,?,?)",id,jwt.getSubject(),report,title,candidate.getBytes(),reference==null?null:reference.getBytes());
        return ApiResponse.ok(Map.of("id",id,"state","queued"));
    }
    @GetMapping("/api/v1/reports/{report}/media-jobs")
    public ApiResponse<?> jobs(@PathVariable String report,@AuthenticationPrincipal Jwt jwt) {
        return ApiResponse.ok(db.queryForList("SELECT id,title,state,error,result_id,updated_at FROM media_review_jobs WHERE report_id=? AND owner_id=? ORDER BY created_at DESC LIMIT 20",report,jwt.getSubject()));
    }
    @PostMapping("/api/v1/internal/media-jobs/claim")
    public ApiResponse<?> claim() {
        var rows=db.queryForList("UPDATE media_review_jobs SET state='running',updated_at=now() WHERE id=(SELECT id FROM media_review_jobs WHERE state='queued' ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING id,candidate,reference");
        return ApiResponse.ok(rows);
    }
    public record Finished(Map<String,Object> result,String error) {}
    @PostMapping("/api/v1/internal/media-jobs/{id}/finish")
    @Transactional
    public ApiResponse<?> finish(@PathVariable String id,@RequestBody Finished request) throws Exception {
        var jobs=db.queryForList("SELECT report_id,title,state FROM media_review_jobs WHERE id=? FOR UPDATE",id);
        if(jobs.isEmpty() || !"running".equals(jobs.getFirst().get("state"))) throw BusinessException.conflict("核验任务未在执行");
        if(request.error()!=null) {
            db.update("UPDATE media_review_jobs SET state='failed',error=?,candidate=''::bytea,reference=NULL,updated_at=now() WHERE id=?","媒体处理失败或中断；请检查视频格式、时长及本机处理服务后重新提交。",id);
            return ApiResponse.ok(Map.of("state","failed"));
        }
        var result=request.result();
        if(result==null || !"reference_media_comparison.v1".equals(result.get("schema_version")) || !"not_checked".equals(result.get("deepfake_detection"))) throw BusinessException.badRequest("媒体结果格式不正确");
        String encoded=json.writeValueAsString(result);
        if(encoded.length()>200000) throw BusinessException.badRequest("核验结果过大");
        String review=IdGen.next("med"); var job=jobs.getFirst();
        db.update("INSERT INTO media_reviews(id,report_id,title,result) VALUES (?,?,?,?::jsonb)",review,job.get("report_id"),job.get("title"),encoded);
        db.update("UPDATE media_review_jobs SET state='completed',result_id=?,candidate=''::bytea,reference=NULL,updated_at=now() WHERE id=?",review,id);
        return ApiResponse.ok(Map.of("state","completed","result_id",review));
    }
    @Scheduled(fixedDelay=60000)
    public void expireInterrupted() {
        db.update("UPDATE media_review_jobs SET state='failed',error='媒体处理超时，结果未知；请重新提交。',candidate=''::bytea,reference=NULL,updated_at=now() WHERE state='running' AND updated_at<now()-interval '10 minutes'");
    }
}
