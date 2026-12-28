# Innovative WorkSphere — Project Memory

## Project Objective

Build a secure, multi-tenant browser-based employee and task management system. Managers assign work, review evidence and track team progress. Employees use their browser dashboard to act on assigned work. Do not add desktop software or employee device/activity monitoring. Production deployment is explicitly deferred.

## Current Architecture

Modular monolith: Django/DRF and ASGI Channels backend, React/Vite browser, PostgreSQL target, Redis Channels layer and database-backed notification outbox worker. Existing Django apps remain at the repository's current paths; do not move working apps only to match a suggested folder layout.

## Technology Stack

- Python, Django, Django REST Framework, SimpleJWT cookie issuance, Django Channels and Daphne.
- React, Vite, plain CSS and Fetch.
- PostgreSQL and Redis are CI/production targets; local tests currently run with SQLite and in-memory Channels.
- GitHub Actions checks backend/frontend and builds container images without publishing/deploying.
- Browser auth uses HttpOnly SameSite=Lax cookies, CSRF protection and an in-memory session marker. REST Bearer authentication is disabled.

## Active Modules

- `accounts`: email identity, verification, reset, cookie login/refresh/logout.
- `organizations`: organizations and role memberships.
- `people`: employee profiles, departments, teams, scoped employee onboarding.
- `projects`: team-owned projects with team-scoped API access and lifecycle fields.
- `tasks`: assignments, employee transitions, evidence and manager review history.
- `attendance`: explicit browser clock-in/out and manual task/project timesheets; no device or desktop activity data.
- `helpdesk`: private text tickets and replies scoped to requester/team/organization.
- `analytics`: scoped task summaries, date trends, overdue/on-time/review measures and aggregate CSV/Excel/PDF exports.
- `notifications`: inbox, authenticated WebSocket and retryable outbox delivery.
- `automation`: management-scoped task-event notification rules, idempotent execution history, audit, rate limiting and manual failure retry.
- `audit`: append-only organization/membership/department/team/employee/task/project, attendance/leave/timesheet/shift, collaboration, assets, private-document access and automation events; admin/HR-only tenant-scoped read API. Private content and review comments are excluded from metadata.
- `work_sessions`: migration history only; retained to drop retired tables on upgrades.
- Frontend: role dashboards, Employee directory, tasks, approvals, reports and notifications.

## Retired and Prohibited Features

Desktop client, device/work-session APIs, app/idle activity events and analytics are retired. No screenshots, app usage, window titles, keystrokes, clipboard, browser history or hidden monitoring. Preserve historical migrations; do not restore the features.

## Current Development Phase

Phase 3 is complete locally with PostgreSQL concurrent-transition tests. Phase 7 live Redis outbox delivery is verified locally. Phase 9 has tenant-configurable audit retention and an evidence-backed report index; larger-tenant query plans remain open. Phase 11 — Projects and advanced task management complete. Phase 12 has employee invitations, browser attendance, manager-reviewed attendance corrections/monthly summaries, manual timesheets, organization-configurable leave accrual/holiday/weekend rules, and shift patterns/assignments. Attendance linkage/overtime and guided lifecycle automation remain open. Phase 13 has tested helpdesk, calendar, announcements, assets and private-PDF slices; configurable SLA targets, policy form and ticket status display exist, but reminders, document retention/encryption, recurrence and calendar sync remain open. Phase 14 now includes custom organization-timezone date windows, scoped department/team/employee/project/status filters, aggregate CSV/Excel/PDF export, manager review turnaround and rework metrics; HR reviews/goals remain absent. Phase 15 is in progress: task-event notification rules and configurable approaching/overdue deadline reminders are implemented; broader domain actions and optional AI remain open. Phase 16 local verification passed; production telemetry/alerts, hosted CI, and resolution or risk acceptance of a low Pillow advisory remain open. Generated OpenAPI remains excluded by user request.

## Implemented Features

- Verified registration, organization membership, employee/team records, employee directory, manager employee onboarding with generated unique ID, and CSV import.
- Task assignment, acceptance, start, evidence submission, manager approval/rejection, resubmission and immutable transition history.
- Manager and employee dashboards, task-only analytics, inbox and WebSocket notifications with transactional outbox/retry and polling fallback.
- Docker/Compose and CI configuration exist, but production deployment is not approved or performed.

## Business Rules

- Tenant access requires active organization membership and is enforced in backend querysets and object/workflow checks.
- Employees act only on their own assigned tasks; managers/team leads are scoped to managed teams.
- Employees cannot approve their own tasks. Manager onboarding requires an existing active verified account and at least one team managed by that manager.
- Use Django migrations for schema changes; do not run destructive migrations against non-disposable data without explicit authorization.

## Security Rules

- Deny access by default and enforce authorization in the backend.
- Use HttpOnly cookies and CSRF; never persist JWTs in Web Storage or send REST Bearer tokens.
- Keep secrets, passwords, local databases and private employee data out of docs/source/checkpoints.
- Preserve WebSocket origin, cookie, active-membership and subprotocol checks.
- No production deployment, cloud provisioning, paid service, external data transfer, push or remote release under the current prompt.

## Database Changes

- Historical migrations cover accounts, organizations, people, tasks, notifications and retired work sessions.
- Employee onboarding and REST auth audit introduced no schema migration.
- `audit.0001_initial` creates the append-only business event table, organization/action/created indexes, and audit ownership constraints.
- `audit.0002_auditretentionpolicy` adds an optional tenant-configured audit-retention period.
- `audit.0002_auditretentionpolicy` adds optional organization-configured retention. No policy means no deletion; a daily Compose worker runs the prune command in execute mode.
- `projects.0001_initial` creates team-owned projects with status, optional dates, creator, uniqueness and team/status index. It is applied to local SQLite.
- `tasks.0002_task_project` adds an optional `SET_NULL` task-to-project relation and is applied to local SQLite.
- `projects.0002_projectmilestone` adds project-owned milestone checkpoints and is applied to local SQLite.
- `tasks.0003_taskdependency` adds same-project prerequisite links and is applied to local SQLite.
- `tasks.0004_taskchecklistitem` adds ordered task checklist items and is applied to local SQLite.
- `tasks.0005_tasktemplate_task_template_tasktemplatechecklistitem_and_more` adds team-scoped reusable templates, ordered template checklist definitions, and an optional source-template link on Task. It is applied to local SQLite.
- `tasks.0006_tasktransition_task_rev_status_time_idx` adds a report lookup index justified by a PostgreSQL plan comparison on 20,000 synthetic task transitions.
- `attendance.0001_initial` adds tenant/team-scoped attendance intervals and one-open-record-per-employee constraint. It is applied to local SQLite.
- `attendance.0002_timesheet_timesheetentry_and_more` adds organization-scoped manual timesheets and task/project-linked entries. It is applied to local SQLite after backing up to `/private/tmp/Innovative-WorkSphere-before-timesheets-migration.sqlite3`.
- `attendance.0003_leavetype_leaverequest_and_more` adds configurable org-owned leave policy types and reviewed leave requests. It is applied locally after backing up to `/private/tmp/Innovative-WorkSphere-before-leave-workflows-migration.sqlite3`.
- `helpdesk.0001_initial` adds tenant-owned support tickets, text replies and a status/update index. It is applied to local SQLite.
- Latest `makemigrations --check --dry-run` after the template migration reported no changes.
- Local SQLite includes demo account/profile data; never copy the database into source control or checkpoints.

## API Changes

- Removed global SimpleJWT Bearer authentication from DRF. Protected browser REST requests use cookie JWT or Django session auth; unsafe cookie writes require CSRF.
- Added `GET /api/v1/organizations/{uuid}/audit-events/` for Company Admin/HR Admin; it is read-only and tenant scoped.
- Added `GET/PUT/DELETE /api/v1/organizations/{uuid}/audit-retention/` for Company Admin/HR Admin. Retention runs only after the organization sets a period; the command defaults to dry-run and records a prune summary event.
- Added team-scoped project list/create and detail/update endpoints at `/api/v1/organizations/{uuid}/projects/`.
- Task creation accepts optional `project_id`; task responses expose the linked project ID/name and enforce the assignee’s team membership.
- Project API responses include linked, completed and cancelled task counts plus a calculated percentage; no extra stored progress field is used.
- Nested project milestone APIs support scoped list/create/read/status updates; milestone dates are bounded by the project schedule.
- Task dependency APIs support scoped list/add/remove; cycles and cross-project links are rejected, and task start waits until prerequisites are approved.
- Task checklist APIs let managers define items before acceptance and employees update completion while working; submission is blocked until all items are complete.
- Task-template APIs let management roles create, list, edit and remove team-scoped templates. Task assignment can copy template defaults/checklists; existing tasks retain their own copied values if the template changes or is removed.
- Attendance APIs let members clock themselves in/out using server timestamps and read records allowed by their role/team scope. Duplicate open intervals and clock-out without an open interval return HTTP 409.
- Timesheet APIs/UI let employees enter task/project time, submit, correct rejected sheets, and let authorized managers review and approve/reject. Approved records lock; exports and policy-based time rules are still open.
- The Attendance browser module summarizes open/completed visible records and filters them by employee and attendance state.
- Helpdesk APIs and browser UI let employees create private tickets and authorized managers reply/update status; audit metadata excludes ticket/reply content.
- Existing auth, organization, people, task, analytics and notification endpoints remain.
- Generated OpenAPI schema is intentionally out of scope; no external API key or provider is used.

## Frontend Changes

- API client no longer attaches `Authorization: Bearer`; all requests include browser cookies and unsafe requests include CSRF.
- Navigation label is `Employee`; directory heading is `Employees`.
- Manager can add a verified employee by email; backend creates/reuses membership, profile, unique code and managed-team membership.
- Projects navigation lists accessible team projects; managers/admins can create a project with team, status and dates.
- Task assignment includes an optional project selector; task cards show project names. The API rejects projects outside the active organization, manager scope, or assigned employee team.
- Managers can add/remove same-project prerequisites before a dependent task is accepted; employees see blockers and cannot start until every prerequisite is approved.

## Tests Added

- Reject legacy REST Bearer JWT authentication.
- Reject an untrusted WebSocket Origin.
- Test Team Lead employee-directory team scope (also fixes a duplicate Python test method name that previously overwrote this case).
- Test append-only audit instance and queryset behavior, organization correlation IDs, audit read authorization, and recording of employee/membership/team/task business actions.
- Test project team scope, employee read-only visibility, date validation, task-to-project team validation and browser project/task assignment.
- Test project completion rollups and browser progress presentation, including cancelled-task exclusion.
- Test milestone API scope/date rules, audit changes, and browser create/status-update workflows.
- Test dependency project scope, cycle prevention, manager writes, employee read-only access and blocked task starts.
- Test checklist role windows, completion updates and submit blocking in backend/API and browser workflows.
- Test template role/team scope, CRUD, task creation from template, copied checklists and browser manager workflows.
- Test attendance duplicate/open-state conflicts, employee self-scope, manager managed-team scope and browser clock-in/out.
- Test manager attendance summary and employee/state filters in the browser.
- Test helpdesk tenant/team/requester visibility, management status updates, scoped replies, audit content privacy and browser ticket workflows.
- Updated frontend API contract tests to assert cookie credentials and CSRF on writes.
- Test dynamic module guidance and task progress across roles, including workflow stages, requested-change instructions, task/employee search and status filters, and navigation actions.

## Actual Verification Results

Phase 14 PDF export adds a management-only downloadable report containing the selected dates, scoped summary metrics and daily created/approved trend. CSV, Excel and PDF use the same report query filters. ReportLab is declared in backend requirements. Full backend suite passed 150 tests; frontend suite passed 64; production build, Django check, migration-drift check and `git diff --check` passed. Local PDF route returned 401 without auth (expected) and UI returned 200. No migration was needed. `pip check` reports unrelated pre-existing global conflicts involving langchain-community/pydantic-settings, Spyder/bcrypt, and aiobotocore/botocore. Source checkpoint: `/private/tmp/Innovative-WorkSphere-phase14-pdf-prechange.tar.gz`.

Phase 16 local verification: all manager, employee and Company Admin Playwright journeys passed; axe-core WCAG 2.2 A/AA scans passed on five views (manager Overview/Reports/Automation, employee Overview, admin Overview) with zero violations; no unexpected browser errors. A 120-request/12-worker health smoke completed with zero errors (p95 129.7 ms). Local PostgreSQL 18 custom dump/restore passed, with 56 migration records and the disposable row verified. The full backend suite passed 202 tests against PostgreSQL plus Redis, including real WebSocket/outbox delivery and audit retention. Frontend tests passed 83; production build passed. npm found zero advisories across 104 packages. `pip-audit` found one low Pillow 13.0.0 advisory; the configured package index does not offer the patched 13.1.0 yet. Production telemetry and hosted CI remain unverified because no host was selected and no code was pushed.

Phase 15 automation: manager/team-lead rule APIs and UI cover task assigned/started/submitted/approved/changes-requested events plus approaching/overdue deadlines. Deadline lead time/repeat cadence is configurable (1–720 elapsed hours). Compose runs a scheduler every 60 seconds; failed executions retry with exponential backoff capped at one hour and stop after eight automatic attempts, while management can manually retry. Execution records are idempotent and audit scoped; archiving preserves history. Employees cannot configure/read rules; managers and team leads are limited to their managed teams. `automation.0005_alter_automationrule_trigger` adds the task-started event choice and is applied locally. Full suite: backend 168, frontend 66; production build passed. AI remains absent and no provider/API key is used. Broader domain events/actions and the optional AI module remain open.

## Known Issues

- Generated OpenAPI schema is not included by user request; the app uses its existing local Django APIs and needs no external API key.
- Project milestones, task dependencies, checklists, progress rollups, task templates, manual attendance, helpdesk, shared team calendar, organization announcements, team asset inventory and private PDF employee documents have tested slices. Operational reports include custom date ranges, authorized filters, overdue counts, approval trends, on-time approvals, review turnaround, rework counts and management-only aggregate CSV/Excel/PDF exports. Policy-based HR reviews/goals remain absent. Phase 15 automation is partial; additional domain actions and the AI assistant are not implemented.
- Local Chromium verified manager login, hidden private Documents navigation, custom date/status filters and CSV download. Phase 16 multi-role Playwright journeys and axe-core WCAG A/AA scans passed locally with zero violations; bounded health load smoke and PostgreSQL backup/restore passed. These do not certify production capacity or accessibility. See `TEST_RECONCILIATION.md` for the remaining Pillow advisory and hosted verification gaps.

## Blockers

- Docker CLI is unavailable, so Compose parsing/container tests cannot run locally.
- Shift patterns and assignments now define weekdays, start/end times, overnight shifts and break minutes; attendance is not yet reconciled against the schedule and overtime is not calculated. Leave types and balances support organization-configured working weekdays, holidays and optional monthly accrual; no entitlement defaults are assumed. Monthly attendance aggregates use explicit browser clock records and do not infer device activity or payroll.
- Helpdesk retention, SLA, escalation, deletion and attachment-storage policies are not defined. The current ticket slice is text-only and has no delete or attachment endpoint.
- Employee document PDFs use a local private filesystem/named volume; application-level encryption and automatic retention are not configured. Define encrypted storage/backups and retention before production.
- Local app servers are running at `http://127.0.0.1:5173/` (Vite) and `http://127.0.0.1:8011/` (Django) for browser verification.
- No production host/domain or secrets have been selected; production work is intentionally deferred.
- Sensitive HR policy details and extended platform role semantics need owner decisions before those domains are implemented.

## Pending Work

- Phase 12 attendance/overtime reconciliation and guided lifecycle checklists remain open. Phase 13 SLA UI/reminders, private document retention/encryption and calendar recurrence/sync remain. Phase 14 HR evaluation features remain. Phase 15 needs broader domain events/actions and the optional AI module. Phase 16 production telemetry and the Pillow dependency advisory remain.
- Generated OpenAPI is excluded by user request. No external API key is used.
- Do not deploy or push.

## Next Recommended Actions

1. Define document retention and encrypted storage/backup requirements before production.
2. Define which additional business domains and authorized actions Phase 15 automation should cover, and the optional AI boundaries.
3. Resolve or explicitly accept the current low Pillow advisory and define production telemetry/alerting after a host is selected.

## Deployment Status

Not deployed. No cloud infrastructure was provisioned, no production database was touched and no release was published. Local development only. See `docs/DEPLOYMENT_GUIDE.md` for configuration that must remain unexecuted until separately authorized.

## Milestone Log

### 2026-12-22 — Initial project inspection, docs, and Phase 1 backend

- Confirmed the writable `Innovative-WorkSphere` directory was empty. The unrelated `plastic-bussiness` directory contains a marketplace and is not reused.
- Saved a pre-change checkpoint for the prior Desktop-level Git worktree in `/private/tmp/Innovative-WorkSphere-pre-change-checkpoint/`.
- Added initial project audit and design documents.
- Added and tested Phase 1 API behaviors. RED runs confirmed missing organization and authentication routes before implementation. Focused and full backend suites passed locally (details below).

### 2026-12-22 — Phase 2 people and access control

- Added employee, department, team, and team membership records and scoped APIs.
- Added account email verification, verified-user organization membership management, atomic employee status/membership changes, manager/team-scoped employee reads, pagination, search/filter, and all-or-nothing CSV imports.
- Wrote failing endpoint tests before adding missing registration, organization membership, people, CSV import, and login-throttle behaviors.

### 2026-12-22 — Phase 3 tasks and approval

- Added organization-scoped task list/create/detail, accept/start/submit/approve/reject, submission history, and transition history APIs.
- Added team-scoped manager assignment/review, employee-only self transitions, self-approval prevention, evidence validation, atomic state changes, and append-only transition rows.
- Added eight API/model tests after confirming the missing task routes failed first.

### 2026-12-22 — Phase 4 web dashboards

- Added the React/Vite client with JWT session handling, organization creation/switching, role-scoped people and task screens, and manager review actions.
- Connected the UI to organization, membership, employee, and task APIs. Metrics are computed from API responses; the client has loading, error, and empty states.
- Added React Testing Library/Vitest interaction and API contract tests, plus a frontend CI job.
- Verified the test-first flow: UI/API tests failed before implementation because the modules were missing; final client suite passes.

## Verification

- `cd backend && python manage.py test`: 57 backend tests passed.
- `cd frontend && npm test`: 11 frontend tests passed; `npm run build`: production bundle generated.
- `python manage.py migrate --noinput`: task migration applied successfully to local SQLite; prior account, organization, and people migrations were already applied.
- `python manage.py check`: passed; `python manage.py makemigrations --check --dry-run`: no drift.
- Phase 1/2 previously passed with `DEBUG=False` and CI-like secret/host/email settings, using local SQLite. The latest 57-test run used local SQLite with default development settings. PostgreSQL execution remains unverified locally.
- CI YAML parsed locally with backend and frontend jobs. Browser DevTools automation is unavailable in this session; local HTTP smoke check served the Vite app and confirmed the `/api` proxy returns the expected unauthenticated 401. React interaction tests and production build passed. GitHub Actions run is blocked: connector repeatedly reports OAuth `redirect_uri` mismatch and local `gh` reports an invalid token; current project has no independent remote.

### 2026-12-22 — Phase 5 desktop foundation

- Added `work_sessions` device and work-session models, constraints, migration, employee-scoped APIs, and services for safe device registration and explicit start/stop.
- Added a visible PySide6 desktop app with sign-in, organization selection, device registration, current-session display, start/stop controls, and logout. Network requests run on Qt worker threads; JWTs stay in memory and only a non-secret installation UUID is persisted locally.
- Added OS adapter status interfaces and plain UI copy explaining that Phase 5 requests no activity-monitoring permission and collects no activity data.
- Added desktop CI job and the PySide6 launch command `python -m desktop`.
- TDD evidence: backend and desktop client tests were run while endpoints/client modules were absent and failed as expected; then the six backend tests and nine desktop tests passed.
- Local desktop tests use Qt's offscreen platform. Native GUI behavior on Windows/Linux and GitHub-hosted CI are still unverified here.

### 2026-12-22 — Phase 6 activity sync implementation (retired 2026-12-22)

- Added `ActivityEvent` and `work_sessions.0002_activityevent`. Batch ingestion is scoped to the authenticated employee, device, and linked work session. Retries are idempotent; unknown data such as window titles and employee IDs is rejected; timestamps are bounded; revoked devices cannot sync or re-register themselves.
- Added once-per-minute opt-in sampling of executable/bundle IDs and idle duration while a session is active. Windows/macOS adapters use OS APIs; Linux uses X11 tools and reports Wayland as unavailable. The app does not request window titles or inspect input content.
- Added authenticated-encrypted queue files, OS credential-store keys, acknowledgement-based removal, integrity checks, size bounds, and capped exponential retry intervals. Queue uploads remain grouped by their original session.
- Local verification: backend suite 70 passed, desktop suite 22 passed, frontend suite 11 passed and production build succeeded. Migration drift, system checks, migration application, and local HTTP checks passed.
- Current host is macOS 27.3 on Apple Silicon. The native adapter and permission status resolve, `/usr/bin/osascript` and the CoreGraphics idle API are present, and the offscreen desktop suite passes (22 tests). One user-approved sample attempt returned no snapshot: CoreGraphics reported zero active displays in this execution session. The temporary work session was stopped and no activity event was stored. Windows/X11/Wayland capture remains unverified; GitHub-hosted CI cannot run until project remote/authentication are fixed. The PySide6 window cannot appear in this session because the runtime reports “no screens available”.
- Local web and API servers are running at `http://127.0.0.1:5173/` and `http://127.0.0.1:8000/`. Pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-phase6-prechange.tar.gz`.

### 2026-12-22 — Phase 7 initial analytics and notifications

- Added tenant/team-scoped 30-day analytics for active people, task status counts, work-session duration, application use, and idle intervals. The React Reports view fetches the live API when opened.
- Added persisted notifications for task assignment, submission for review, approval, and requested changes. The authenticated inbox supports mark-as-read; the web app polls every 30 seconds.
- Added `notifications.0001_initial`; analytics uses existing task/session/activity records and needs no extra table.
- Local verification: backend suite 74 passed, frontend suite 15 passed and production build succeeded, desktop regression suite 22 passed. Migration and Django checks passed. The manager account loaded Reports and Inbox through the live API (HTTP 200).
- WebSocket push and Redis-backed asynchronous delivery were pending at this checkpoint. Phase 7 continued in the entry below. Checkpoint: `/private/tmp/Innovative-WorkSphere-phase7-prechange.tar.gz`.

### 2026-12-22 — Phase 7 authenticated real-time notifications

- Added Daphne/Channels ASGI routing, JWT authentication in a dedicated WebSocket subprotocol, active organization membership checks, and recipient-only notification groups.
- Notification events publish after the database transaction commits. Redis backs Channels in CI and production; local debug uses the in-memory layer. The React inbox renders live events and retains 30-second polling as fallback.
- Added authenticated/tenant-scoped WebSocket consumer tests and frontend live-event tests. Full backend suite: 77 passed; frontend suite: 17 passed and production build passed; desktop regression: 22 passed. Django checks and migration-drift check passed; no schema migration was needed.
- CI now starts Redis for backend checks. CI YAML parses locally and production-like Django settings pass with the CI email backend. GitHub-hosted CI and a real Redis service are not available in this environment. Checkpoint: `/private/tmp/Innovative-WorkSphere-phase7-realtime-prechange.tar.gz`.
- Starting Daphne for a live loopback smoke test failed because this execution environment denies socket binding (`Operation not permitted`). Consumer behavior is covered by Channels `WebsocketCommunicator`; the React live-event path is covered by frontend interaction tests.

### 2026-12-22 — Manager and employee work dashboards

- Replaced the generic overview with role-specific work views. Managers see workload grouped by employee, task counts by state, due dates, and an assignment entry point. Employees see their own assigned, in-progress, awaiting-review, and completed totals plus recent work.
- Manager assignment now accepts a due date through the existing task API. Employee acceptance/start transitions create manager notifications; WebSocket receipt refreshes workspace task data, with a 30-second visible-tab refresh fallback.
- Added `notifications.0002_alter_notification_kind` for task-progress notifications. Backend full suite: 80 passed; frontend suite: 20 passed and production build succeeded. Django check and migration-drift check passed.
- Backup: `/private/tmp/Innovative-WorkSphere-role-dashboards-prechange.tar.gz`. Local frontend and backend servers were stopped; deployment target remains unselected.

### 2026-12-22 — Manager evidence review

- Task list responses now include the latest submitted completion evidence only for tasks awaiting review. The manager approval card shows that evidence before approve/request-changes actions.

### 2026-12-22 — Manager employee creation

- Managers can add an existing verified WorkSphere account directly from People by email. The API creates or reuses its employee membership, assigns the next unused `EMP-0001` style organization-wide code, and adds the profile to the manager's first managed team.
- Added API tests for generated-code collision avoidance, team scope, and missing-team validation, plus a browser interaction test. No database migration was required. Full backend suite: 90 passed; frontend suite: 24 passed; production build succeeded.

### 2026-12-22 — Phase 8 portable deployment package

- Added a Docker Compose stack for PostgreSQL, Redis, one-shot migrations/static collection, Django/Daphne, and React/Nginx. The application service is bound to loopback by default so the host can put it behind a trusted TLS proxy. Added health checks, persistent database/Redis/static volumes, and non-root application images.
- Added a database-backed `GET /api/v1/health/` deployment readiness endpoint, Nginx API/WebSocket proxying, an example environment file with blank required secrets, and a GitHub Actions container validation/build job that does not publish or deploy images.
- Updated deployment, architecture, API, README, and testing documentation. No schema change or database migration was required.
- Verification at that checkpoint: backend `manage.py check`, `makemigrations --check --dry-run`, and full suite passed (81 tests); frontend suite passed (20 tests) and production build succeeded. Compose and CI YAML parsed locally and the Compose dependency graph was checked.
- Docker Compose is not installed in this environment, so Compose CLI validation, container image builds, and Nginx container validation were not run locally. GitHub-hosted CI has not run because GitHub authentication/remote access remains unavailable. No services were started and no deployment was attempted because a target host/domain and environment-specific secrets have not been selected.
- Pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-deployment-packaging-prechange.tar.gz`.

### 2026-12-22 — Phase 7 report ranges and task trends

- Added validated 7/30/90-day report selection, period-scoped task counts, and a daily task-creation series. The manager Reports view now fetches the selected range and displays the trend; tenant and managed-team scope continues to come from the existing server-side employee queryset.
- Added backend API tests for period filtering, daily trend output, and invalid-range rejection, plus frontend API and dashboard selector tests. TDD RED confirmed ignored range and accepted invalid range before implementation.
- No database migration was required. Django system check and migration-drift check passed; backend suite passed (83 tests), frontend suite passed (21 tests) with production build successful, and desktop regression suite passed (22 tests).
- Pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-phase7-reports-prechange.tar.gz`.

### 2026-12-22 — Phase 7 durable asynchronous notification delivery

- Added a notification outbox row in the same transaction as each new persisted notification. A separate Django management worker claims ready rows with a two-minute lease, sends them to authenticated Redis Channels groups, marks successful delivery, and retries failures with capped exponential backoff. Expired leases are reclaimable after worker interruption. Duplicate event keys still create only one notification and delivery intent.
- Added migrations `notifications.0003_notificationoutbox` and `notifications.0004_alter_notificationoutbox_attempts`.
- Added tests for atomic delivery intent persistence, duplicate suppression, successful group dispatch, retry timing, lease recovery, and live WebSocket receipt through the worker.
- Added the worker to Compose and CI image builds; updated deployment and architecture docs. Django checks and migration-drift checks passed; backend suite passed (89 tests), frontend suite passed (21 tests) and production build succeeded, and desktop regression suite passed (22 tests). Compose and CI YAML parsed locally.
- Docker CLI is unavailable, so `docker compose config`, image builds, and live Redis container delivery were not run. The outbox and WebSocket path passed tests with Django's in-memory Channels layer. GitHub-hosted CI remains unrun.
- Pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-async-notifications-prechange.tar.gz`.

### 2026-12-22 — Phase 6 macOS native preflight

- Verified this host is macOS 27.3 arm64, `create_adapter("darwin")` selects `MacOSAdapter`, its permission status is visible, `/usr/bin/osascript` exists, and the CoreGraphics idle API symbol is available. These checks did not query the foreground application or idle duration.
- `QT_QPA_PLATFORM=offscreen python -m unittest discover -s desktop/tests -v`: 22 tests passed.
- Native capture remains unverified because this execution session has zero active displays even after the user approved one sample; the active work session was stopped and no event was stored. Windows, X11, and Wayland need matching native runtimes; remote CI access is still unavailable.
- No application code or database schema changed. Pre-checkpoint: `/private/tmp/Innovative-WorkSphere-phase6-macos-verification-prechange.tar.gz`.

### 2026-12-22 — Removed desktop activity monitoring

- Removed foreground-application and idle-time sampling from the desktop client, along with its opt-in controls, activity history, encrypted local queue, and related Python dependencies.
- Removed activity-event upload/read APIs and backend model/services, app/idle analytics, and the Reports activity section. Kept explicit work-session start/stop, device registration, task tracking, and manager review.
- Added migration `work_sessions.0003_remove_activityevent_activity_org_emp_time_idx_and_more`, which drops the activity-event table when applied. No production host is configured.

### 2026-12-22 — Removed desktop client and work sessions

- Removed the PySide6 desktop client, its CI job, and the desktop-only bearer login/refresh endpoints. Browser cookie authentication remains the only user authentication flow.
- Removed device-registration and work-session APIs, models, and report metrics. The task dashboards and task-only analytics remain the manager/employee work tracking system.
- Added migration `work_sessions.0004_remove_device_device_org_employee_idx_and_more`, which drops the retired Device and WorkSession tables. No production database is connected.
- Verification: Django check and migration-drift check pass; backend suite 87/87, frontend suite 23/23 and production build pass; CI and Compose YAML parse successfully. GitHub Actions has not run this change.

### 2026-12-22 — Browser authentication hardening

- Migrated browser login, refresh, and logout to HttpOnly SameSite=Lax JWT cookies with CSRF validation on state-changing requests. The frontend stores only an in-memory signed-in marker and CSRF value, restores sessions through an authenticated API, and sends the access cookie for WebSocket authentication.
- Browser login, refresh, and logout use HttpOnly SameSite=Lax JWT cookies with CSRF validation. Added backend coverage for cookie flags, CSRF enforcement, refresh rotation, logout/replay, and cookie-authenticated WebSockets; frontend coverage verifies no JWT storage/subprotocol exposure.
- No database schema migration is needed. Verification passed: full backend suite 94/94, frontend suite 23/23 and production build, desktop suite 22/22, Django system check, and migration-drift check. Live cookie login, protected organization read, refresh rotation, and logout also passed. Production deployment still needs a selected host/domain and configured secrets.

### 2026-12-22 — Production security preflight

- Added production HTTPS redirect defaults and a startup guard requiring `TRUST_PROXY_SSL=True` when redirects are enabled behind a TLS proxy. Added configurable HSTS duration/subdomain/preload settings; the example leaves HSTS off until the production hostname and all relevant HTTPS routes are verified.
- Updated the example environment, CI's plain-HTTP test settings, deployment guide, roadmap, and test strategy. Added three deployment-settings tests. Full backend suite passed (97), frontend passed (23) with production build, and desktop passed (22); Django check and migration-drift check passed. Compose and CI YAML parsed.
- Django's deployment check reports HSTS warnings while the example intentionally leaves HSTS disabled. No host/domain has been selected, Docker is unavailable locally, and no production deployment was attempted. No database migration is needed.

### 2026-12-22 — Local Vite CSRF origin fix

- Added the local Vite origins (`localhost` and `127.0.0.1`, ports 5173/5174) to Django's trusted origins only while `DEBUG=True`. Production origins come only from the explicit `CSRF_TRUSTED_ORIGINS` environment variable, documented for split frontend/API hosting.
- Regression tests prove the reported `http://127.0.0.1:5174` login succeeds and production does not inherit development origins. Full backend suite passed (99), frontend passed (23) with production build, and desktop passed (22); Django checks and migration-drift check passed. The focused origin tests also pass with `DEBUG=False` as in CI. A live Vite-proxy login, protected organization read, refresh, and logout all passed.
- No schema migration is needed.

### 2026-12-22 — PostgreSQL backup/restore CI proof

- Added a CI step that creates a custom-format dump after migrations, restores it into a separate fresh database, and compares Django migration-record counts. Updated the deployment and testing guides.
- Locally initialized a disposable PostgreSQL 18 cluster, migrated the application, dumped/restored the database, and confirmed all 41 migration records in the restored DB. Full backend suite passed against this PostgreSQL cluster plus Redis (99 tests); frontend passed 23 tests/build and desktop passed 22 tests. No schema migration was needed.
- Docker and GitHub-hosted CI remain unavailable here. Production backup encryption, retention, off-host storage, and restore drills remain pending.

### 2026-12-23 — Manager employee onboarding and Employee navigation

- Managers can add an existing active account with a verified email from the Employee area. The API creates/reuses its EMPLOYEE membership and profile, allocates the next unused organization-wide `EMP-0001` style employee code, and places the employee on the manager's managed team. The manager must already own a team.
- The navigation label is `Employee`; the directory page heading is `Employees`. Admin/HR profile management remains available.
- Created a local demo employee profile `EMP-0001` in the SQLite development database. Its login password is kept out of this file. No production or remote database was changed.
- No schema migration was required for employee onboarding or the navigation label. Backend suite passed 90 tests; frontend suite passed 24 tests; Vite production build succeeded. Django migration-drift check reported no changes. Local frontend (`127.0.0.1:5174`) and API (`127.0.0.1:8011`) health checks returned HTTP 200.
- A pre-refresh workspace checkpoint is at `/private/tmp/Innovative-WorkSphere-before-ai-md-refresh.tar.gz`.

### 2026-12-23 — Phase 09 repository audit and cookie-only REST auth

- Reconciled test history: retired 14 work-session API tests were replaced with two route-retirement tests (99 to 87); manager onboarding added three tests (87 to 90); Phase 09 adds Team Lead scope, WebSocket Origin and Bearer-rejection coverage (90 to 93). No tests were deleted to improve pass rates.
- Confirmed existing `AllowedHostsOriginValidator` rejects an untrusted WebSocket Origin. Fixed a duplicate Python test method name that had silently overwritten a manager-scope test; the distinct Team Lead test now executes.
- Found global REST Bearer auth still accepted a valid token (baseline HTTP 200). Removed it; cookie/session auth remains. Frontend stopped attaching Bearer headers and now uses CSRF for all unsafe calls. RED tests showed the old behavior first; focused tests passed after the fix.
- Added current-state, feature inventory, security audit and test reconciliation docs; corrected stale API and architecture statements. Existing `SYSTEM_ARCHITECTURE.md` is the canonical architecture doc; no duplicate `ARCHITECTURE.md` was created.
- Full local verification: backend 93 passed, frontend 24 passed, frontend production build passed, Django system check passed, migration drift check reported no changes. No migration was added. Docker CLI is unavailable, so Compose validation was not run. No push or deployment occurred.
- Pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-phase09-audit-prechange.tar.gz`.

### 2026-12-23 — Phase 09 business audit-event foundation

- Added an append-only `AuditEvent` model and `audit.0001_initial`, correlation-ID middleware, and a tenant-scoped, admin/HR-only `GET /api/v1/organizations/{uuid}/audit-events/` endpoint.
- Recorded organization, membership, employee, department, team, team-membership, and task workflow changes in their existing business transactions. Event metadata is limited to identifiers, statuses, and changed field names; comments, evidence, credentials, and tokens are omitted.
- Added instance/queryset mutation protection and model, API authorization, event recording, and correlation-ID tests. Verification after this integration: backend 100/100 passed; frontend 24/24 passed; Vite production build, Django system check, and migration-drift check passed.
- Phase 09 remains partial pending query/index review, retention policy, and broader browser security/E2E coverage. Generated schema is excluded by user request. Docker-backed checks, push, and deployment were not performed.
- Safe pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-phase09-audit-events-prechange.tar.gz`.

### 2026-12-23 — Phase 10 module guidance UI

- Started Phase 10 with a contextual module guide above the active screen. Its explanation and next action update when navigating Overview, Inbox, Employee, Reports, Tasks, or Approvals, and task guidance varies for managers and employees.
- Added a regression test that confirmed the guide was missing before implementation, then verified module changes and manager-specific task guidance after implementation.
- Responsive layout stacks the guide action on narrow screens; the guide uses a named, live-updating region and a keyboard-accessible button.
- Frontend focused suite: 13 passed; full suite: 25 passed; production build passed. No database or API changes.
- Pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-phase10-ui-prechange.tar.gz`.

### 2026-12-23 — Phase 10 task progress guidance

- Task cards now show the assigned → accepted → in progress → review → approved workflow and highlight the current step. Rejected tasks explain what each role needs to do next; cancelled tasks show a clear closed state.
- Added task journey regression coverage. The missing-progress RED tests failed first; focused frontend suite then passed 14/14 and full suite passed 26/26. Vite production build passed; no API or database changes.
- Safe pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-phase10-task-progress-prechange.tar.gz`.

### 2026-12-23 — Phase 10 task filters

- Added live client-side search across task title, description and employee details, with status and manager employee filters. Result count updates as filters change; empty results offer a single clear action. Employee roles can search/status-filter only within their existing self-scoped task data.
- The task-filter regression test first failed because filter controls were absent; after implementation the focused suite passed 15/15 and full frontend suite passed 27/27 with a production build. No backend, API or database changes.
- Safe pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-phase10-task-filters-prechange.tar.gz`.

### 2026-12-23 — Phase 10 employee directory filters

- Added search by employee name, email, designation, and generated employee code, plus active/inactive status filtering. Results remain limited to the employee data already scoped by the backend.
- Test-first regression failed before the controls existed; focused frontend suite passed 16/16 after implementation. Full frontend suite passed 28/28 and production build passed. No backend, API, or database changes.
- Safe pre-change checkpoint: `/private/tmp/Innovative-WorkSphere-phase10-employee-filters-prechange.tar.gz`.

## Current deployment status

- The app is a browser-based system; the desktop client and device activity tracking were removed at the user's request.
- Production host/domain and deployment secrets have not been selected. Deployment, TLS proxy configuration, production backup retention, and production restore drills remain pending.
- Continue to use Django migrations for schema changes. Do not store passwords, tokens, or local database contents in project documentation or version control.


### 2026-12-23 — Phase 12 shift scheduling slice

- Added `ShiftPattern` and `ShiftAssignment` in `attendance.0005_shiftpattern_shiftassignment_and_more`, applied locally after a SQLite backup at `/private/tmp/Innovative-WorkSphere-before-shift-schedules-migration.sqlite3`.
- Company Admin/HR configure named patterns with weekdays, start/end, overnight flag and break minutes. Managers/team leads assign effective-dated patterns within managed teams; employees can read their own schedule. Overlapping assignments and invalid patterns/dates are rejected; writes emit audit events.
- Frontend includes the Shifts workspace for pattern configuration, team assignment and employee schedule viewing. Focused tests and browser coverage verify role boundaries and schedule visibility.
- Remaining Phase 12 work: reconcile shifts with attendance, compute exceptions/overtime, define leave accrual and holiday/weekend policy, and implement guided onboarding/offboarding. Phase 12 is not complete.

### 2026-12-23 — Phase 12 manual timesheet slice

- Added organization-scoped timesheet and entry records with task/project references, date, duration, billable flag, period status, review metadata and database constraints. `attendance.0002_timesheet_timesheetentry_and_more` is applied locally after backup.
- Added draft creation, employee correction/resubmission, manager/HR/admin approval or reasoned rejection, role/team scoping, immutable approved state and audit events. Browser UI supports entry, submit and team review.
- Focused backend tests cover employee create/submit, manager approve/lock, reject/correct/resubmit, duplicate periods, scoped CSV export and formula neutralization. Full suite counts and browser verification are recorded in `docs/TEST_RECONCILIATION.md`.
- Phase 12 remains incomplete: shifts are configurable and assignable, but attendance reconciliation/overtime calculation and guided onboarding/offboarding remain open. Organization-configured leave accrual, holidays and working weekdays are implemented. Attendance corrections and scoped monthly summaries now exist.

### 2026-12-23 — Audit coverage and query response sizing

- Timesheet list responses now use the existing 20-row page-number pagination. The browser API loader already follows `next` links; CSV exports remain complete for the caller's scope.
- Private employee document downloads now create an audit event after the file opens successfully. Timesheet review events record the resulting state but no longer copy free-text review comments into audit metadata.
- Updated the audit/security/feature inventories. PostgreSQL query-plan capture and retention decisions remain open. Automated tests were not run for this continuation.

### 2026-12-23 — Phase 3 concurrency verification

- Added PostgreSQL-only multi-connection task race tests for duplicate employee acceptance and competing manager approval/rejection. Each case requires one committed transition/decision and one conflict.
- The full task suite passed 33 tests against a disposable local PostgreSQL 18 cluster. Phase 3 is complete locally.
- The first full-backend PostgreSQL run found five invitation-flow errors because `select_for_update()` included a nullable joined team row. Changed the lock scope to `of=("self",)`; invitation tests passed 9/9 and the full backend suite then passed 197/197 on PostgreSQL. Hosted CI was not run.

### 2026-12-23 — Phases 7 and 9 local operations

- Added an opt-in real-Redis integration test for cookie-authenticated WebSocket delivery from the notification outbox. It passed against a disposable native Redis instance.
- Added organization-configurable audit retention, Company Admin/HR Admin policy endpoints, an explicit dry-run-first prune command and a daily Compose worker. No policy means no pruning; execution records a minimal summary event.
- Captured PostgreSQL plans for a synthetic 20,000-transition report dataset. Added the task/status/descending-created-time composite index after the repeated latest-submission lookup changed from bitmap scan plus per-row sort to index-only scan. Observed elapsed query time changed from 80.1 ms to 35.5 ms in this synthetic run; this is not a production-capacity result.
- `python manage.py check`, migration-drift check, Compose YAML parsing, frontend tests (83), frontend build, and the full PostgreSQL + Redis backend suite (202) passed. Hosted CI, Docker Compose runtime and production telemetry remain unverified.

### 2026-12-23 — Phase 12 leave policy rules

- Added organization holiday dates and leave-type working weekdays. Leave requests and balances count configured workdays and exclude tenant holidays; periods with zero eligible days are rejected.
- Added optional monthly leave accrual, capped by an explicitly configured annual allowance. Credits use completed monthly anniversaries from the later of employee joining date and leave-year start; null accrual keeps the existing allowance behavior.
- Added Company Admin/HR holiday create/delete routes and audit events; leave-policy and holiday tests passed (8 tests in `attendance.test_leave`). Migration: `attendance.0006_organizationholiday_leavetype_accrual_days_per_month_and_more`.
- Remaining Phase 12 work includes guided onboarding/offboarding and connecting configured shift patterns to attendance exception/overtime review. No legal entitlement defaults were introduced.

### 2026-12-23 — Phase 13 helpdesk SLA foundation

- Added an organization SLA policy with explicit elapsed-hour response and resolution targets, ticket due timestamps, first staff response timestamp and resolved timestamp. SLA policy writes are Company Admin/HR Admin only and audited.
- Focused helpdesk API suite passed 4 tests. Migration `helpdesk.0002_supportticket_first_responded_at_and_more` was applied locally after backing up SQLite to `/private/tmp/Innovative-WorkSphere-before-helpdesk-sla-migration.sqlite3`.
- The browser now has an Admin/HR SLA policy form and ticket deadline/response/resolution status display. Reminder/escalation scheduling remains open.

### 2026-12-23 — Phase 4 dashboard verification closure

- Ran the built React frontend through local Nginx with the project CSP and API proxy. Dashboard HTML, Django health proxy and bundled Poppins font returned HTTP 200.
- Playwright verified Company Admin, HR Admin, Manager and Employee journeys. Twelve WCAG 2.2 A/AA scans passed with zero violations, no page exceptions, and sidebar scroll to the bottom navigation passed at 1280×640.
- Production-host checks remain grouped with deployment phases because no external target host is selected. E2E temporary organizations/users were removed.

### 2026-12-28 — Master audit and task-assignment regression check

- Inspected the repository instructions and current architecture, feature, security, role-permission and testing docs before edits. Runtime inventory: 17 Django apps (including the historical `work_sessions` migration app), 18 workspace modules, 3 authentication/setup screens and 108 registered `/api/` URL patterns.
- Confirmed task creation uses the role-scoped `TaskSerializer` assignee queryset, atomic task + initial transition + audit write, followed by notification/outbox creation in the atomic API flow. The exact production HTTP 500 could not be root-caused: this audit had no authorized production traceback/log access or demo credentials, and production writes were prohibited.
- Added a backend regression test for Company Admin, HR Admin, Manager and Team Lead task creation with an optional null project and future deadline. It verifies HTTP 201, persistence, initial history, assigned-user notification and employee visibility; an Employee assignment attempt is denied with 403 and creates no task. The focused test passed.
- Local full backend suite passed 232 tests with 4 skips when supplied the same CI-only `DOCUMENT_ENCRYPTION_KEYS` test value used by `.github/workflows/ci.yml`. A run without that environment setting produced six encrypted-upload test errors; this is local test configuration, not an application bypass. The notification outbox's “Channel layer is not configured” warning is deliberately exercised by its retry/backoff test; focused outbox suite passed 6/6.
- Django system checks and migration drift check passed. Frontend tests passed 93/93 and Vite production build passed. The new backend role-assignment regression test separately passed 1/1; the full 231-test run occurred before that test was added.
- No schema migration, database record change, production API write, deployment, Git push or infrastructure/environment change was performed during this audit. Browser E2E across all roles, production traceback confirmation, and local Docker/Redis integration remain unverified. See `docs/MASTER_AUDIT_2026-12-28.md`.
