# Phase 7: Special Request Routing and Staff Escalation

## 1. Overview
Phase 7 connects Phase 6 AI requirement extraction (`requirement_extraction_service.py`) and Phase 5 grounded FAQ unanswered-question detection (`faq_assistant_service.py`) to an operational, MySQL-backed workflow in `backend/app/services/request_routing_service.py` and `backend/app/models/request_routing.py`.

Key capabilities:
1. **Automatic Special Request Creation:** Validated `COMPLETED` requirement extractions from registration notes (`REGISTRATION_FORM`) and AI chat (`AI_CHAT`) route into `special_requests` with preserved `original_request_text`, category mapping, initial status `UNASSIGNED` (or `PENDING_REVIEW` when `unclear`), and `staff_internal_alerts`.
2. **Idempotent Routing & Safe Retries:** SHA-256 `idempotency_key` unique constraints (`uq_sr_idempotency`, `uq_esc_idempotency`, `uq_sia_idempotency`) guarantee no duplicate special requests, escalations, or alerts on repeat requests or `POST /api/admin/analyses/<id>/retry`. Failed AI analyses (`analysis_status='FAILED'`) never create special requests; malformed LLM FAQ outputs (`trusted_ai_output=False`) never create trusted escalation tickets.
3. **Unanswered Question Escalation:** Verified unanswered FAQ or coordinator-needed queries (`requires_escalation: true`, `answer_status: "unanswered"`, `trusted_ai_output: true`) create `escalations` records (`ESC-00001+`, status `PENDING_ASSIGNMENT`) plus internal coordinator alerts.
4. **Role-Based Assignment, Status Lifecycle, Internal Notes & Audit History:**
   - `SUPER_ADMIN` and `COORDINATOR` assign/reassign staff (`PATCH /requests/<id>/assign`, `PATCH /escalations/<id>/assign`), manage escalations, and retry failed analyses.
   - `EVENT_STAFF` accounts (`assigned_event_id`) are strictly scoped to their assigned event (`403 EVENT_SCOPE_FORBIDDEN` for other events) and blocked from coordinator-only endpoints (`403 INSUFFICIENT_ROLE`).
   - All creations, assignments, reassignments, status transitions, and internal notes append immutable audit entries to `request_activity_history`.
   - Internal staff notes (`staff_internal_notes`) are accessible only via protected `/api/admin/...` endpoints and are never exposed on public attendee or chat responses.
   - **No Automatic Approval:** Special requests are never automatically approved by AI; staff/coordinator review is required.
   - **Scope Boundary & Phase 8 Notifications:** Phase 7 logs internal database-backed alerts in `staff_internal_alerts`. In Phase 8, creating a special request, creating an escalation, assigning/reassigning staff, or changing a special request's status also enqueues outbox email notifications in `notification_logs` (`SPECIAL_REQUEST_RECEIVED`, `STAFF_REQUEST_ALERT`, `ESCALATION_CREATED`, `REQUEST_ASSIGNED`, `REQUEST_STATUS_UPDATE`) without exposing internal staff notes. SMS and WhatsApp remain outside Phase 8 scope.

## 2. Routing & Status Rules

### Category Mapping (`CATEGORY_ROUTING_MAP`)
- `wheelchair_access` -> `ACCESSIBILITY`, priority `HIGH`, target role `EVENT_STAFF`
- `mobility_assistance` -> `MOBILITY`, priority `HIGH`, target role `EVENT_STAFF`
- `visual_accessibility`, `hearing_accessibility` -> `VISUAL_HEARING`, priority `HIGH`, target role `EVENT_STAFF`
- `communication_support` -> `LANGUAGE`, priority `HIGH`, target role `EVENT_STAFF`
- `dietary_accommodation` -> `DIETARY`, priority `MEDIUM`, target role `EVENT_STAFF`
- `other_accommodation`, `unclear` -> `OTHER`, priority `MEDIUM`, target role `COORDINATOR`

### Transition Enforcement (`409 INVALID_STATUS_TRANSITION`)
- Special Requests cannot jump backward from `RESOLVED`, `FULFILLED`, `REJECTED`, or `CLOSED` back to `UNASSIGNED`, `PENDING`, or `IN_PROGRESS`, nor jump directly from `UNASSIGNED` to `CLOSED`.
- Escalations follow `PENDING_ASSIGNMENT -> ASSIGNED -> IN_PROGRESS / AWAITING_CLARIFICATION -> ANSWERED -> RESOLVED -> CLOSED` (with `DISMISSED` allowed before completion) and block backward transitions after resolution.
