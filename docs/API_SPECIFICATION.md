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
- `POST /api/v1/auth/token/desktop/` and `/api/v1/auth/token/refresh/desktop/` — desktop bearer-token login and refresh.
- `POST /api/v1/auth/logout/` — blacklist the authenticated user's refresh token and clear browser auth cookies.
- Login and registration endpoints are rate-limited by IP.

Organization create accepts `name` and `timezone`; it does not accept an owner, role, or caller-controlled membership. Pagination, filtering, and OpenAPI generation are part of the API foundation.

## People routes implemented

- `GET/POST /api/v1/organizations/{uuid}/departments/`; `GET/PATCH /departments/{uuid}/`.
- `GET/POST /api/v1/organizations/{uuid}/employees/`; `GET/PATCH /employees/{uuid}/`.
- `GET/POST /api/v1/organizations/{uuid}/teams/`; `GET/PATCH /teams/{uuid}/`.
- `GET/POST /api/v1/organizations/{uuid}/teams/{uuid}/members/`.
- `GET/POST /api/v1/organizations/{uuid}/memberships/`; `GET/PATCH /memberships/{uuid}/`.
- `POST /api/v1/organizations/{uuid}/employees/import/` — all-or-nothing CSV import (up to 1000 rows / 2 MB) for verified accounts.

Employee creation links to an existing user with an active membership in the same organization. Employee status updates deactivate/reactivate only that organization's membership, leaving the user's other organizations untouched. Employee directory reads are self-only for employees and manager-team scoped for managers/team leads.

Employee users can register without creating an organization, verify email, then be added by a company admin/HR admin using the verified account email. CSV import adds active memberships for verified accounts when needed. Attendance workflows remain planned; notifications and reports are implemented as described below.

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

State path: `ASSIGNED → ACCEPTED → IN_PROGRESS → SUBMITTED_FOR_REVIEW → APPROVED/REJECTED`; rejected work may return to review through another submission. Out-of-order changes return HTTP 409. Employees see only their assigned tasks; managers/team leads see tasks assigned to employees in managed teams.

## Desktop device and work-session routes implemented

All routes below require an authenticated user with an active organization membership and active employee profile. Device and session results are scoped to that employee.

- `GET/POST /api/v1/organizations/{uuid}/devices/` — list the employee's devices or register/update an active device using `installation_id`, `name`, and `platform` (`WINDOWS`, `MACOS`, `LINUX`, `OTHER`). A revoked installation cannot be reactivated by the client.
- `GET /api/v1/organizations/{uuid}/work-sessions/current/` — return the active session or JSON `null`.
- `POST /api/v1/organizations/{uuid}/work-sessions/start/` — start a session for an owned, non-revoked `device_id`; returns HTTP 409 if that employee already has an active session.
- `POST /api/v1/organizations/{uuid}/work-sessions/{session_uuid}/stop/` — stop the employee's active session.
- `POST /api/v1/organizations/{uuid}/activity-events/batch/` — upload 1–100 events with `device_id`, `session_id`, and event records. IDs are unique per device; retries return acknowledged IDs without duplicate rows. Each event must belong to the authenticated employee's device and work session.
- `GET /api/v1/organizations/{uuid}/activity-events/me/` — paginated activity history for the authenticated employee only.

Application events contain only an executable/bundle `application_id`, approved category, duration, event ID, and UTC time. Idle events contain duration and time only. Unknown fields (including employee IDs and window titles) are rejected. Timestamps more than five minutes in the future or older than 30 days are rejected. Revoked devices cannot sync or reactivate themselves.

## Contract rules

Never trust request-supplied `user_id`, `organization_id`, or `employee_id` as authority. Use authenticated principal and scoped queryset. Use stable UUID identifiers, explicit validation, pagination, and idempotency for retryable ingestion/state changes.

## Status

This contract has executable tests for authentication, organization, people, task, device, work-session, activity batch, analytics, notification routes, and authenticated WebSocket notification delivery. OpenAPI schema generation is still pending.

## Analytics and notification routes implemented

- `GET /api/v1/organizations/{uuid}/analytics/summary/?period_days=30` — report for the last 7, 30 (default), or 90 days. Returns period-scoped task status counts and per-day task creation counts alongside active people, active/completed work sessions, app usage, and idle time. Unsupported periods return HTTP 400. Company admins/HR see active organization employees; managers/team leads see employees in teams they manage; employees see their own data.
- `GET /api/v1/organizations/{uuid}/notifications/` — paginated inbox for the authenticated organization member, with total unread count.
- `POST /api/v1/organizations/{uuid}/notifications/{notification_uuid}/read/` — idempotently mark the caller's own notification as read. Other recipients' IDs return 404.

Task assignment, employee acceptance/start, submission, approval, and requested changes create recipient-specific notifications and transactional outbox rows. A separate worker dispatches events to authenticated Channels groups and retries failed deliveries; delivery is at least once, and clients deduplicate by notification ID. Managers can track progress from employee task summaries and receive acceptance/start updates. The browser opens `/ws/organizations/{uuid}/notifications/` with the `worksphere.notifications.v1` subprotocol; the HttpOnly access cookie authenticates it. Desktop/legacy bearer clients may use the `worksphere.jwt.{access_token}` and `worksphere.notifications.v1` subprotocols. The ASGI app validates the short-lived JWT and active organization membership before subscribing the user to a private notification group. REST inbox polling every 30 seconds remains the fallback when WebSocket delivery is unavailable.
