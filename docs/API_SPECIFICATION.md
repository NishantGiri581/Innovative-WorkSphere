# API specification

All application endpoints are versioned under `/api/v1/`. JSON errors use standard HTTP status codes and DRF validation detail. Protected endpoints require authenticated identity; tenant access is derived from memberships.

## Phase 1 endpoints

- `GET /api/v1/health/` — public deployment readiness check; verifies database access and returns only `{"status":"ok"}`.
- `POST /api/v1/auth/register/` — create an inactive account; optionally create its organization and initial company-admin membership atomically. Sends an email verification link.
- `POST /api/v1/auth/verify-email/` — validate a time-limited email token before activating a registered account.
- `POST /api/v1/auth/password-reset/` — request a reset link; response does not reveal whether the email exists.
- `POST /api/v1/auth/password-reset/confirm/` — validate the one-time reset token, update the password, and blacklist outstanding refresh tokens.
- `POST /api/v1/organizations/` — authenticated user creates an organization and becomes its initial company admin in one transaction.
- `GET /api/v1/organizations/` — list only organizations where the requester has an active membership.
- `GET /api/v1/organizations/{uuid}/` — retrieve only when the requester has an active membership.
- `GET /api/v1/auth/csrf/` — set the CSRF cookie and return a masked token for `X-CSRFToken` on browser writes.
- `POST /api/v1/auth/token/` — browser login; sets HttpOnly, SameSite=Lax access/refresh cookies and returns no JWT in JSON. Login requires CSRF.
- `GET /api/v1/auth/session/` — restore a browser session using the access cookie.
- `POST /api/v1/auth/token/refresh/` — browser refresh using the HttpOnly refresh cookie; rotates the refresh token and requires CSRF.
- `POST /api/v1/auth/logout/` — blacklist the authenticated user's refresh token and clear browser auth cookies.
- Login and registration endpoints are rate-limited by IP.

Organization create accepts `name` and `timezone`; it does not accept an owner, role, or caller-controlled membership. Pagination and filtering are part of the API foundation. Generated OpenAPI schema is excluded by user request.

## People routes implemented

- `GET/POST /api/v1/organizations/{uuid}/departments/`; `GET/PATCH /departments/{uuid}/`.
- `GET/POST /api/v1/organizations/{uuid}/employees/`; `GET/PATCH /employees/{uuid}/`.
- `GET/POST /api/v1/organizations/{uuid}/teams/`; `GET/PATCH /teams/{uuid}/`.
- `GET/POST /api/v1/organizations/{uuid}/teams/{uuid}/members/`.
- `GET/POST /api/v1/organizations/{uuid}/memberships/`; `GET/PATCH /memberships/{uuid}/`.
- `POST /api/v1/organizations/{uuid}/employees/import/` — all-or-nothing CSV import (up to 1000 rows / 2 MB) for verified accounts.
- `GET/POST /api/v1/organizations/{uuid}/employee-lifecycle-checklists/` — HR/Admin list organization checklists or create an onboarding/offboarding checklist from built-in steps or an organization template.
- `PATCH /api/v1/organizations/{uuid}/employee-lifecycle-checklists/{checklist_uuid}/items/{item_uuid}/` — HR/Admin complete or reopen a step; checklist status follows required steps and each change is audited.
- `GET/POST /api/v1/organizations/{uuid}/employee-lifecycle-checklist-templates/`; `GET/PATCH/DELETE /employee-lifecycle-checklist-templates/{template_uuid}/` — Company Admin/HR Admin manage reusable organization-scoped onboarding/offboarding steps.
- `POST /api/v1/organizations/{uuid}/employees/{employee_uuid}/offboard/` — HR/Admin deactivate organization access after the employee's offboarding checklist is complete; employee and checklist must belong to the active organization.
- `GET /api/v1/organizations/{uuid}/audit-events/` — paginated append-only business audit events; Company Admin and HR Admin only.
- `GET /api/v1/organizations/{uuid}/audit-events/export/?action=...&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` — filtered organization-local-date CSV for Company Admin/HR Admin; private no-store response with spreadsheet formula escaping.
- `GET/PUT/DELETE /api/v1/organizations/{uuid}/audit-retention/` — read, configure, or disable the organization audit retention period; Company Admin and HR Admin only. No policy means no records are pruned. The scheduled worker runs a dry-run-safe management command daily.
- `GET/POST /api/v1/organizations/{uuid}/projects/` — list/create team-owned projects.
- `GET/PATCH /api/v1/organizations/{uuid}/projects/{project_uuid}/` — retrieve/update a project.

Projects require an existing team in the active organization. Company Admin/HR Admin can manage any organization team; Managers/Team Leads can manage projects for teams they manage; Employees can read projects for teams they belong to. Project names are case-insensitively unique within a team; due date cannot precede start date.
Project responses include `task_count`, `completed_task_count`, `cancelled_task_count`, and `progress_percent`. Approved tasks are complete; cancelled tasks do not reduce the percentage. Empty projects report zero percent.

Milestone routes are nested under a visible project:

- `GET/POST /api/v1/organizations/{uuid}/projects/{project_uuid}/milestones/` — list or add project milestones.
- `GET/PATCH /api/v1/organizations/{uuid}/projects/{project_uuid}/milestones/{milestone_uuid}/` — read or update a milestone.

Milestones have title, description, Planned/In progress/Completed/Cancelled status and optional due date. The due date must fit inside the parent project’s optional start/due dates. Employees can read milestones for visible team projects; Company Admin/HR Admin, Managers and Team Leads can create and update within their project scope.

Company admins/HR can create profiles for active organization members and choose their employee code. Managers can instead `POST /employees/` with `{ "email": "verified-account@example.com", "designation": "Analyst", "team_id": "..." }`; the account must be active with a verified email. If the manager owns one team, `team_id` may be omitted; with multiple teams the manager must select one they manage. The API creates or reuses the active EMPLOYEE membership and generates the next unused organization-wide `EMP-0001` style code. Managers cannot choose or override generated employee codes through this flow. Employee status updates deactivate/reactivate only that organization's membership, leaving the user's other organizations untouched. Employee directory reads are self-only for employees and manager-team scoped for managers/team leads.

Employee users can register without creating an organization and verify their email. A company admin/HR or a manager of a team can add the verified account using the flows above. CSV import adds active memberships for verified accounts when needed.

## Employee invitation routes

- `GET/POST /api/v1/organizations/{uuid}/invitations/` — management roles list scoped invitations or send an organization-specific invitation with `email`, `role`, optional `team_id`, and optional `designation`.
- `DELETE /api/v1/organizations/{uuid}/invitations/{invitation_uuid}/` — cancel an unaccepted invitation and invalidate its token.
- `POST /api/v1/organizations/{uuid}/invitations/{invitation_uuid}/resend/` — rotate the single-use token and resend after a one-minute cooldown; invitation sends are throttled.
- `POST /api/v1/invitations/accept/` — accepts `{ "token": "...", "password": "..." }`; password is required only for a new account. Existing accounts retain their password.

Invitation tokens are 256-bit random values. Only their SHA-256 digest is stored; the raw token is included in an email link fragment so it is not sent in HTTP requests or referrer headers. Invitations expire after seven days, can be accepted once, and acceptance verifies the invitation email, activates a new account, creates membership/profile/team assignment atomically, and records audit events. Managers/team leads can invite employees only and must explicitly choose one of their managed teams. Company Admin can invite all organization roles; HR Admin cannot grant Company Admin. Local debug email uses Django's console backend unless SMTP settings override it.

## Task routes implemented

All routes below are under `/api/v1/organizations/{uuid}/` and require active organization membership.

- `GET/POST tasks/` — list scoped tasks or create an assigned task. Company admin/HR can assign across the organization; managers/team leads can assign only to employees in teams they manage.
- `GET tasks/{task_uuid}/` — retrieve a task visible to the requester.
- `POST tasks/{task_uuid}/accept/` — assigned employee accepts an assigned task.
- `POST tasks/{task_uuid}/start/` — assigned employee starts an accepted task.
- `POST tasks/{task_uuid}/submit/` — assigned employee submits non-empty `evidence`; rejected tasks can be resubmitted, preserving earlier submissions.
- `POST tasks/{task_uuid}/approve/` and `/reject/` — authorized manager/HR/admin reviews a submission; accepts optional `comment`.
- `GET tasks/{task_uuid}/submissions/` and `/history/` — read evidence submissions and append-only status transitions.

Task list/detail responses include `latest_evidence` while the task is awaiting review. It is scoped with the task queryset, and managers can read only tasks in their managed teams.
Task create accepts optional `project_id`; responses return `project_id` and nullable `project_name`. A selected project must be in the active organization and within the requester’s managed-team scope. The assigned employee must belong to that project’s team. Omitting the project keeps the task ungrouped.
Task responses include dependency summaries, `blocked_by_dependencies`, and `unmet_dependency_count`. A task can start only after all its prerequisites are approved.

- `GET/POST /api/v1/organizations/{uuid}/tasks/{task_uuid}/dependencies/` — list or add same-project prerequisite tasks.
- `DELETE /api/v1/organizations/{uuid}/tasks/{task_uuid}/dependencies/{dependency_uuid}/` — remove a prerequisite before the dependent task is accepted.

Only management roles can change dependency links, only while the dependent task remains assigned. Cycles, self-links, cross-project links and cancelled prerequisites are rejected.

Task checklist routes:

- `GET/POST /api/v1/organizations/{uuid}/tasks/{task_uuid}/checklist/` — read checklist items or add an item before the task is accepted.
- `PATCH/DELETE /api/v1/organizations/{uuid}/tasks/{task_uuid}/checklist/{item_uuid}/` — the assigned employee checks/unchecks an item while working; managers can remove items before acceptance.

Task submission returns HTTP 409 until every checklist item is complete. Tasks without checklist items keep the existing submission flow.

Task template routes:

- `GET/POST /api/v1/organizations/{uuid}/task-templates/` — management roles list or create templates scoped to a team; managers/team leads only see teams they manage.
- `GET/PATCH/DELETE /api/v1/organizations/{uuid}/task-templates/{template_uuid}/` — retrieve, edit or remove a scoped template. Existing tasks retain their copied checklist if the source template changes or is deleted.
- `POST /api/v1/organizations/{uuid}/tasks/` accepts `template_id` with `assigned_to_id`; it copies task defaults and checklist steps into the new task. Assignee and project must match the template team.

## Manual attendance routes

- `GET /api/v1/organizations/{uuid}/attendance/` — list attendance records visible to the active member. Employees see their own records, managers/team leads see their own and managed-team records, and Company Admin/HR Admin see the organization.
- `POST /api/v1/organizations/{uuid}/attendance/clock-in/` — create a record using server time for the authenticated user's active employee profile. Rejects a second open record with HTTP 409.
- `POST /api/v1/organizations/{uuid}/attendance/clock-out/` — close the user's open record using server time. Returns HTTP 409 if there is no open record.
- `GET /api/v1/organizations/{uuid}/attendance/monthly-summary/?month=YYYY-MM` — return scoped manual hours, configured scheduled days/hours, scheduled days without a clock record, shortfall and above-shift duration.

Attendance writes require browser CSRF protection and are audit logged. Clients cannot submit timestamps. The monthly reconciliation compares manual intervals with the effective-dated shift pattern for each local date and excludes configured organization holidays. It is informational and does not calculate payroll or legal overtime entitlements.

## Leave policy and holiday routes

- `GET/POST /api/v1/organizations/{uuid}/leave-types/` — active members list active policies; Company Admin/HR Admin create policies.
- `GET/PATCH /api/v1/organizations/{uuid}/leave-types/{leave_type_uuid}/` — read/update a tenant policy; Company Admin/HR Admin only may update it.
- `GET/POST /api/v1/organizations/{uuid}/holidays/` — list organization holiday dates or add one; Company Admin/HR Admin may add.
- `DELETE /api/v1/organizations/{uuid}/holidays/{holiday_uuid}/` — remove a configured organization holiday; Company Admin/HR Admin only.
- Leave type `working_weekdays` is a non-empty list using Python weekday numbers (Monday `0` through Sunday `6`). The default includes all seven days, preserving calendar-day counting until configured.
- Set `accrual_days_per_month` to enable accrual. The service credits completed monthly anniversaries from the later of employee joining date and leave-year start, and caps accrued allowance at `annual_allowance_days`. Null monthly accrual keeps the existing full configured annual allowance.
- Requests and balances count only configured working weekdays outside the organization's holiday dates; half-days count as `0.5`. A period with no working days is rejected. Configure values to match the organization's own policy.

## Shift scheduling routes

- `GET /api/v1/organizations/{uuid}/shift-patterns/` — list active patterns for members; Company Admin/HR Admin can also see inactive patterns.
- `POST /api/v1/organizations/{uuid}/shift-patterns/` — Company Admin/HR Admin configure name, start/end time, overnight flag, break minutes and weekdays.
- `GET/PATCH /api/v1/organizations/{uuid}/shift-patterns/{pattern_uuid}/` — retrieve or update a pattern; Company Admin/HR Admin only may update.
- `GET/POST /api/v1/organizations/{uuid}/shift-assignments/` — list visible schedules or assign a pattern with effective dates. Employees see only their own; managers/team leads see their own and managed teams; Company Admin/HR Admin see the organization. Managers/team leads can assign only managed-team employees.

Patterns and assignments are tenant scoped. Assignments reject inactive patterns, invalid date ranges and overlapping effective periods for the same employee. Create/update/assignment actions are audit logged.

## Helpdesk routes

- `GET/POST /api/v1/organizations/{uuid}/helpdesk/tickets/` — list tickets visible to the active member or open a ticket from the caller's active employee profile; list/detail payloads include authorized attachment metadata.
- `GET /api/v1/organizations/{uuid}/helpdesk/tickets/{ticket_uuid}/` — retrieve a ticket within requester/team/organization scope.
- `PATCH /api/v1/organizations/{uuid}/helpdesk/tickets/{ticket_uuid}/` — management roles update the ticket status (`OPEN`, `IN_PROGRESS`, `RESOLVED`).
- `GET/POST /api/v1/organizations/{uuid}/helpdesk/tickets/{ticket_uuid}/messages/` — read or add a text reply within the ticket's visibility scope.
- `GET/POST /api/v1/organizations/{uuid}/helpdesk/tickets/{ticket_uuid}/attachments/` — list metadata or upload a PDF/JPEG/PNG attachment up to 10 MiB within requester/team/organization scope.
- `GET /api/v1/organizations/{uuid}/helpdesk/tickets/{ticket_uuid}/attachments/{attachment_uuid}/download/` — stream a private attachment to an authorized ticket participant.
- `GET/PUT /api/v1/organizations/{uuid}/helpdesk/sla/` — read organization elapsed-hour targets or configure first-response (1–720 hours), resolution (1–2160 hours) and optional attachment retention (1–3650 days); Company Admin/HR Admin may configure.

Ticket IDs outside the active tenant/team scope are hidden as not found. New tickets store response/resolution due timestamps when an SLA policy exists; first staff reply and resolved status set actual timestamps. Audit metadata contains IDs/status only; ticket descriptions, reply bodies and attachment contents are excluded. A polling worker sends idempotent in-app reminders for overdue first responses and resolutions and prunes expired attachments when retention is configured.

## Team calendar routes

- `GET/POST /api/v1/organizations/{uuid}/calendar/events/` — list events visible to the active member or create a team event for management roles.
- `GET/PATCH/DELETE /api/v1/organizations/{uuid}/calendar/events/{event_uuid}/` — retrieve an event within team scope or manage it if authorized.
- `POST/DELETE /api/v1/organizations/{uuid}/calendar/feed-token/` — create/rotate or revoke the caller's private subscription token; only its hash is stored.
- `GET /api/v1/organizations/{uuid}/calendar/feeds/{token}.ics` — public token-authenticated read-only ICS feed, limited to the token owner's current organization/team visibility. Revoking the token immediately returns not found.

Employees read events for their member teams; managers/team leads manage only their teams; Company Admin/HR Admin have organization scope. Event end must be later than start. Events may repeat weekly through a required end date (at most one year). External feeds are read-only; provider write-back and email invite delivery are not part of this contract.

## Reports and analytics

- `GET /api/v1/organizations/{uuid}/analytics/summary/?period_days=7|30|90` — returns task counts and daily creation trend for the authenticated employee, manager's teams or organization admin scope.
- Both routes also accept inclusive `start_date` and `end_date` values in `YYYY-MM-DD` format. Provide both together; they override `period_days` and use the organization's timezone.
- Optional `department_id`, `team_id`, `employee_id`, `project_id`, and `task_status` filters apply to both JSON and CSV reports. People filters intersect the caller's existing scope; project/status filters intersect tenant-scoped tasks. IDs outside the visible scope produce no matching records.
- `GET /api/v1/organizations/{uuid}/analytics/summary/export.csv?period_days=7|30|90` — downloads aggregate task counts, overdue and on-time approval measures, and per-day created/approved counts using the same date and filter parameters. Company/HR admins receive organization scope; managers/team leads receive managed-team scope. Employee access is denied. The export contains no employee names, task titles, or other free text.
- `GET /api/v1/organizations/{uuid}/analytics/summary/export.xlsx?period_days=7|30|90` — downloads the same scoped aggregate measures as a spreadsheet workbook. Custom date and filter parameters match the JSON and CSV routes; employee access is denied.
- `GET /api/v1/organizations/{uuid}/analytics/summary/export.pdf?period_days=7|30|90` — downloads a formatted aggregate report with the selected date range, summary measures and daily task trend. Custom date and filter parameters match the JSON, CSV and Excel routes; employee access is denied.
- The response includes a current scoped `overdue_task_count`, approval count and daily approval trend for the period, and `on_time_completion_count` / nullable `on_time_completion_rate` for approved tasks with deadlines. It also returns `review_decision_count`, `average_review_turnaround_hours` (nullable when there is no submission/decision pair), and `rework_count`.

These are operational aggregates and do not rank or score individual employees. Attendance time, shift or payroll calculations are not included.

## Performance review and goal routes

- `GET/POST /api/v1/organizations/{uuid}/performance/reviews/` — management may create/list draft and shared reviews in organization or managed-team scope; employees list only their own shared/acknowledged reviews.
- `POST /api/v1/organizations/{uuid}/performance/reviews/{review_uuid}/actions/` — management uses `{ "action": "share" }` for a draft; the reviewed employee uses `{ "action": "acknowledge" }` after sharing.
- `GET/POST /api/v1/organizations/{uuid}/performance/goals/` — list scoped goals or create a goal for the caller (employees), an employee in a managed team (managers/team leads), or any active employee (Company/HR Admin).
- `PATCH /api/v1/organizations/{uuid}/performance/goals/{goal_uuid}/` — update scoped goal details/progress; 100% progress marks the goal complete.

Review periods are inclusive dates, one review per employee/period, and optional ratings range from 1 to 5. Private review narrative is not copied to audit metadata. Draft content is visible to authorized management only; shared content becomes visible to the reviewed employee.

Report definitions: task-created counts use `Task.created_at` in the requested organization-local date window; approved-per-day counts use the `APPROVED` transition timestamp; on-time rate divides approved tasks with deadlines approved on or before the deadline by all approved tasks with deadlines; overdue count is the current number of still-open tasks whose deadline has passed, independent of the selected history window. A review decision is an `APPROVED` or `REJECTED` transition in the selected date window. Turnaround is measured from the latest preceding `SUBMITTED_FOR_REVIEW` transition to that decision and averaged across paired decisions; rework counts rejected decisions. All review metrics use the same task scope and filters. CSV, Excel and PDF exports contain aggregate metrics and daily counts, not employee names, task titles or other user-controlled text fields.

## Announcement routes

- `GET /api/v1/organizations/{uuid}/announcements/` — list announcements for any active member of the organization.
- `POST /api/v1/organizations/{uuid}/announcements/` — management roles publish an organization-wide announcement with a title and text body.

Announcements are immediately visible to active members; scheduling, editing, deletion, read receipts and external delivery are not included. Audit metadata does not copy announcement text.

## Asset routes

- `GET/POST /api/v1/organizations/{uuid}/assets/` — list authorized assets or register an organization-unique asset code with name, category, team, optional serial number and optional active team employee assignment.
- `GET/PATCH /api/v1/organizations/{uuid}/assets/{asset_uuid}/` — retrieve an asset or change its assigned employee (management roles only).

Company Admin/HR Admin see and manage organization assets. Managers/team leads see and manage assets on managed teams. Employees see only assigned assets. Assignees must be active members of the asset's team. Asset audit metadata excludes serial numbers.

## Private employee document routes

- `GET/POST /api/v1/organizations/{uuid}/employee-documents/` — employee lists/uploads their own PDF; Company Admin/HR Admin list organization documents or upload for an active organization employee.
- `GET /api/v1/organizations/{uuid}/employee-documents/{document_uuid}/download/` — stream a private PDF as an attachment after server-side authorization.
- `DELETE /api/v1/organizations/{uuid}/employee-documents/{document_uuid}/` — employee deletes their own document; Company Admin/HR Admin can delete organization documents.
- `GET/PUT/DELETE /api/v1/organizations/{uuid}/employee-documents/retention-policy/` — Company/HR Admin configure or disable organization retention in days.

Managers and Team Leads are denied access. Uploads require a PDF extension and signature and are limited to 10 MiB. Files are stored outside static web paths with random server-side names and encrypted at rest with managed Fernet keys; the storage directory is not served by Nginx. Audit metadata stores IDs only. The retention worker previews expired records by default; use `prune_employee_documents --execute` to apply the configured policies. Existing plaintext files must be encrypted with `encrypt_employee_documents` after setting the deployment key.

State path: `ASSIGNED → ACCEPTED → IN_PROGRESS → SUBMITTED_FOR_REVIEW → APPROVED/REJECTED`; rejected work may return to review through another submission. Out-of-order changes return HTTP 409. Employees see only their assigned tasks; managers/team leads see tasks assigned to employees in managed teams.

## Contract rules

Never trust request-supplied `user_id`, `organization_id`, or `employee_id` as authority. Use authenticated principal and scoped queryset. Use stable UUID identifiers, explicit validation, pagination, and idempotency for retryable ingestion/state changes.

## Status

This contract has executable tests for authentication, organization, people, task, analytics, notification, helpdesk, calendar, announcement, asset and private employee-document routes, and authenticated WebSocket notification delivery. A generated OpenAPI schema is excluded by user request. REST authentication is cookie/session based; legacy Bearer JWT authentication is disabled.

## Analytics and notification routes implemented

- `GET /api/v1/organizations/{uuid}/analytics/summary/?period_days=30` — report for the last 7, 30 (default), or 90 days. Returns period-scoped task status counts, per-day task creation counts, and people in scope. Unsupported periods return HTTP 400. Company admins/HR see active organization employees; managers/team leads see employees in teams they manage; employees see their own data.
- Summary and CSV routes accept inclusive custom `start_date` and `end_date`, plus optional `department_id`, `team_id`, `employee_id`, `project_id`, and `task_status`. Dates use the organization timezone; an incomplete or reversed date range returns HTTP 400.
- `GET /api/v1/organizations/{uuid}/analytics/summary/export.csv?period_days=30` — CSV download for the last 7, 30 (default), or 90 days, or the custom date/filter scope. Company admins/HR receive organization-wide aggregate metrics; managers/team leads receive managed-team aggregates. Employees are denied with HTTP 403. The CSV contains no employee names, emails, task titles, or free-text fields.
- `GET /api/v1/organizations/{uuid}/notifications/` — paginated inbox for the authenticated organization member, with total unread count.
- `POST /api/v1/organizations/{uuid}/notifications/{notification_uuid}/read/` — idempotently mark the caller's own notification as read. Other recipients' IDs return 404.

Task assignment, employee acceptance/start, submission, approval, and requested changes create recipient-specific notifications and transactional outbox rows. A separate worker dispatches events to authenticated Channels groups and retries failed deliveries; delivery is at least once, and clients deduplicate by notification ID. Managers can track progress from employee task summaries and receive acceptance/start updates. The browser opens `/ws/organizations/{uuid}/notifications/` with the `worksphere.notifications.v1` subprotocol; the HttpOnly access cookie authenticates it. The ASGI app validates the short-lived JWT and active organization membership before subscribing the user to a private notification group. REST inbox polling every 30 seconds remains the fallback when WebSocket delivery is unavailable.

Audit events are written in the business transaction for organization creation, membership changes, department/team creation and updates, employee creation/status changes, task assignment, and task transitions. Metadata is limited to action state/IDs; task comments, submitted evidence, credentials, and passwords are not copied into the audit record. Events are read-only through the API and limited to Company Admin/HR Admin within the active tenant. The `X-Request-ID` header is accepted only as a UUID; otherwise the server generates a UUID and returns it in the response. Audit retention is not yet configured.

## Workflow automation routes implemented

All routes are nested under `/api/v1/organizations/{uuid}/` and limited to Company Admin, HR Admin, Manager and Team Lead. Managers/Team Leads can access only rules and execution records for teams they manage; employee and non-member access is denied.

- `GET/POST automation/rules/` — list or create a rule with `name`, optional `team_id` (required for Managers/Team Leads), `trigger`, `recipient`, `message`, and optional `is_enabled`.
- `GET/PATCH/DELETE automation/rules/{rule_uuid}/` — inspect, pause/enable or edit a scoped rule; DELETE archives it and preserves execution history. Rules with failed runs must have those runs resolved before archival.
- `GET automation/executions/` — paginated execution history with task/rule names, result, attempts and failure detail.
- `POST automation/executions/{execution_uuid}/retry/` — retry a failed execution; successful executions cannot be replayed.

Supported triggers are `TASK_ASSIGNED`, `TASK_STARTED`, `TASK_SUBMITTED`, `TASK_APPROVED`, `TASK_REJECTED`, `TASK_DEADLINE_APPROACHING`, and `TASK_OVERDUE`; recipients are the assigned active employee or responsible active managers. `TASK_STARTED` fires after the employee's accepted task transitions to in progress. Deadline rules accept `lead_time_hours` and `repeat_every_hours` from 1–720. A one-shot command runs immediately; the Compose scheduler polls once per minute. Deadlines are compared as timezone-aware instants, and overdue repeat intervals are elapsed hours from the stored deadline. Only assigned, accepted, in-progress and changes-requested tasks receive deadline reminders. A unique rule/source-event constraint prevents duplicates, and failed executions receive exponential retry delay capped at one hour, up to eight automatic attempts; management can manually retry. Rule writes and execution retries are rate-limited. Rules never perform task approvals or run user-provided code. Other domain triggers, external email, report/calendar actions, and AI are not part of this slice.
