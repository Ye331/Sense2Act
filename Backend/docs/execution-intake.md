# Execution intake API (integration pending)

All routes use the existing ApiResponse envelope and JWT authentication. Existing security rules restrict POST to analyst/admin. All execution reads and cancellation match the authenticated subject; administrators do not bypass ownership.

| Method | Path | Input / behavior |
| --- | --- | --- |
| POST | `/api/v1/agent-executions` | `report_id`, `instruction` (1–8000 characters), `idempotency_key` (8–100 alphanumeric/underscore/hyphen). Saves intent and frozen context. |
| GET | `/api/v1/agent-executions?report_id=...` | Latest 100 own intents for that report. |
| GET | `/api/v1/agent-executions/{id}` | Own task details; `context_json` contains the serialized snapshot. |
| GET | `/api/v1/agent-executions/{id}/events` | Own task's ordered intake/cancellation events. Cursor pagination pending. |
| POST | `/api/v1/agent-executions/{id}/cancel` | Idempotent cancellation of waiting/queued tasks. |

Duplicate user/key with identical report and instruction returns the same task; different content returns conflict. The database unique key handles concurrent submissions. Missing/foreign task IDs return not found. Report reads use existing ReportService access semantics.

Current intake intentionally records `waiting_user` with `integration_pending` event and no allowed tool actions. There is no cloud scheduler or artifact registration endpoint yet. The UI must not describe intake as successful execution. Five trust dimensions are `not_checked` until task-specific checks are integrated; legacy claim status remains visible separately.

Migration: V11 follows V10. Integration tests for migration, concurrent idempotency and JWT role enforcement are pending Docker availability. OpenAPI baseline must be generated from the application with `mvn test -Dtest=OpenApiBaselineTest -DupdateOpenapi=true` after Docker is available; it has not been hand-edited to pretend this check passed.
