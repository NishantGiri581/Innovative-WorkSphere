# Implementation roadmap

## Completed milestones

- None at the initial application baseline.
- Browser auth hardening (2026-12-22): HttpOnly SameSite=Lax access/refresh cookies, CSRF-protected login/refresh/logout and writes, and cookie-authenticated REST/WebSocket sessions. Full backend suite 94/94, frontend suite 23/23 and production build, Django checks, migration-drift check, and a live cookie login/read/refresh/logout smoke test passed.
- Deployment security preflight (2026-12-22): production defaults HTTPS redirects on and requires trusted proxy SSL forwarding; HSTS settings are configurable and remain off in the example until the deployment hostname and HTTPS paths are verified. Added three configuration tests and explicit CI HTTP-test overrides. Full backend suite 97/97, frontend suite 23/23/build, desktop 22/22, checks, migration drift, and Compose/CI YAML parsing passed.
- Local CSRF origin fix (2026-12-22): allow only the Vite localhost/127.0.0.1 origins on ports 5173 and 5174 while `DEBUG=True`; production gets only explicitly configured `CSRF_TRUSTED_ORIGINS`. Full backend suite 99/99, frontend 23/23/build, desktop 22/22, checks and migration drift passed. Live login from the reported Vite origin, protected organization read, refresh, and logout passed; the same focused tests pass under CI's `DEBUG=False` environment.
- PostgreSQL backup/restore verification (2026-12-22): CI now dumps the migrated database in custom format, restores it into a fresh database, and compares migration records. The same flow passed locally against a disposable PostgreSQL 18 cluster (41 records restored); all 99 backend tests also passed against PostgreSQL and Redis.
- Phase 1 backend (2026-12-22): custom email user and UUID identity, verified registration, JWT obtain/refresh/logout, password reset with refresh-token revocation, organization registration/create/list/detail, atomic creator membership, pagination, validation, throttling, initial migrations, and tenant isolation tests.
- Phase 2 backend (2026-12-22): verified account signup, organization membership management, employee profiles, departments, teams, manager assignment, tenant and role-scoped APIs, offboarding/reactivation, CSV employee import, search/status/department filters, and authorization tests.
- Phase 3 backend (2026-12-22): task assignment, employee transitions, evidence, manager review, resubmission, append-only history, and scoped API tests. The backend suite passed 57 tests locally.
- Phase 4 web client (2026-12-22): React/Vite role-based workspace, live API integration, task workflows, employee/membership management, and loading/error/empty states. Eleven frontend tests and the production build pass locally. The Vite page and `/api` proxy passed a local HTTP smoke check. Browser DevTools and GitHub-hosted CI are not available yet.
- Phase 5 desktop foundation was retired at the user's direction; browser is now the only client.
- Phase 6 desktop activity monitoring has been removed. Migration `work_sessions.0003` drops activity events; `work_sessions.0004` drops device and work-session tables.
- Phase 7 initial slice (2026-12-22): team-scoped 30-day analytics, manager Reports view, persisted task notifications, employee inbox/read APIs, and polling. Local results: 74 backend and 15 frontend tests passed; frontend build passed; desktop regression suite remains green at 22.
- Phase 7 real-time notification slice (2026-12-22): Channels/Daphne ASGI routing, Redis production/CI channel layer, JWT subprotocol authentication, active-membership checks, private per-user groups, durable transactional outbox, retrying background worker, React live inbox updates, and polling fallback.
- Role dashboards (2026-12-22): manager Overview groups task states by employee, shows assigned/in-progress/review/completed counts and due dates, and links to task assignment; employee Overview shows their own task progress. Managers assign priorities/deadlines; employee accept/start transitions notify responsible managers; manager workspace refreshes following task notifications and every 30 seconds while visible. Review cards show latest completion evidence.
- Verification after async notification slice: backend 89 tests, frontend 21 tests, desktop regression 22 tests, production frontend build, Django checks, and migration-drift check pass locally. Compose/CI YAML parses; Docker CLI and GitHub-hosted CI remain unavailable here.
- Manager employee onboarding (2026-12-22): manager adds a verified account, the API creates/reuses employee membership, generates a unique organization employee code, and assigns the employee to the manager's team. Three backend tests cover creation, code collision, and no-team rejection; one frontend interaction test covers the manager flow.
- Employee navigation and REST cookie-only auth (2026-12-23): navigation now reads `Employee`; API client uses cookies and CSRF only; backend rejects legacy Bearer JWT headers. Local full verification before audit: backend 90, frontend 24 and build passed. Audit adds Team Lead scope, rejected WebSocket Origin and rejected Bearer regression tests; post-audit count is recorded in `TEST_RECONCILIATION.md`.
- Phase 09 foundation audit (2026-12-23): current-state, feature, security, role-permission, and test-reconciliation reports added; existing system architecture doc retained; duplicate test-name issue fixed. Business audit-event foundation is implemented and verified; generated OpenAPI is outside the user's requested scope.

## Phase 1 — Authentication and organisation management (complete locally)

Acceptance: custom user identity; secure login/token lifecycle; create/list/retrieve organisations; creator becomes company admin atomically; tenant membership controls visibility; migrations and cross-tenant API tests pass; backend runs locally; CI checks backend and frontend.

## Phase 2 — People and access control (complete locally)

Implemented: email-verified registration, verified-user membership management, employee profiles, departments, teams, manager assignment, pagination, employee search/status/department filters, atomic employee CSV import, role-scoped reads/writes, same-tenant reference validation, employee on/offboarding status linked to organization membership, and cross-tenant/employee privacy tests. Managers can add a verified employee by email; the API creates the profile and membership, assigns a unique organization-wide employee code, and places the employee on a managed team. Employee creation, generated-code collision avoidance, and managed-team visibility are covered by tests.

## Phase 3 — Tasks and approval (100% complete locally)

Implemented and verified: manager assignment, employee accept/start/submit, evidence submission, manager approval/rejection, rejected-task resubmission, append-only transition history, atomic row-locked transitions, tenant/team/assignee authorization, and endpoint tests. Two PostgreSQL-backed multi-connection regressions prove that duplicate accepts commit one transition and concurrent approval/rejection commits one decision. The complete task suite passes locally on PostgreSQL (33 tests). Remote CI remains unverified.

## Phase 4 — Web dashboards (100% complete locally)

Implemented React admin, manager, employee, and HR views backed by organization, membership, employee, and task APIs. Workspace summary values come from fetched records; loading, error, and empty states are present. Frontend tests and production build pass locally. The built frontend was served through the production Nginx config with the restrictive CSP and Django API proxy; root, health proxy and locally bundled Poppins font returned HTTP 200. Playwright journeys passed for Company Admin, HR Admin, Manager and Employee; 12 WCAG scans had zero violations, page exceptions were zero, and the bottom navigation remained reachable by scrolling at 1280×640. External-host checks remain part of Phase 8/16 deployment verification.

## Phase 5 — Desktop foundation (retired)

The desktop app was removed. Employees and managers use the browser.

## Phase 6 — Desktop activity monitoring (removed)

The user does not want a desktop client. The PySide6 client, desktop bearer-token APIs, device registration, work-session APIs, and their database tables have been removed. Employees and managers use the browser task and team workflows.

## Phase 7 — Notifications, analytics, real time (100% complete)

Implemented manager and employee task dashboards, due-date assignment, employee progress notifications, persisted task lifecycle messages, inbox/read actions, authenticated real-time delivery through private Channels groups, a transactional notification outbox with retrying background worker, polling fallback, and manager report date ranges (7/30/90 days) with daily task creation trends. The outbox-to-WebSocket path passes a local integration test against native Redis. GitHub Actions now builds and starts the Compose stack and checks web/API health and Redis ping. Hosted run #7 passed all three jobs, including the container smoke check. Production-host deployment remains Phase 8.

## Phase 8 — Deployment and operations (Vercel request path deployed; production operations still open)

Portable Dockerfiles and a Compose stack for PostgreSQL, Redis, Django/Daphne, React/Nginx, migrations/static files, workers, and health checks are implemented. The Vercel project `innovative-worksphere` is linked to the GitHub repository and `main`; the production frontend and `/api/v1/health/` returned HTTP 200 on 2026-12-26, and the backend health endpoint confirmed database access. Neon environment integration is present. GitHub Actions builds and smoke-checks the Compose runtime.

The Vercel request deployment is not yet a complete production runtime: the checked project configuration uses an in-memory Channels layer, the configured email backend is Django console, private documents use encrypted local filesystem storage, and Compose background workers do not run as Vercel request services. Live WebSocket delivery, invite/reset email, durable private files, deadline/SLA/retention schedules, backup encryption/off-host restore, production alerting, and representative load tests are therefore not verified or available through the current Vercel configuration. Complete these with managed Redis, SMTP, durable encrypted object storage, and an always-on worker/scheduler host (or a verified scheduled-job setup) before calling the hosted app production-ready. Do not run lifecycle or retention workers as concurrent request instances without idempotency/locking guarantees.

Production settings now redirect HTTPS by default when `DEBUG=False`, and startup rejects that redirect unless `TRUST_PROXY_SSL=True`. HSTS duration, subdomain, and preload options are explicit. The example keeps HSTS disabled until the eventual hostname and all applicable HTTPS routes have been verified.

## Phase 09 — Foundation audit and stabilization (complete locally)

Completed in this audit: safe source checkpoint; current-state, feature, security, role-permission, and test-reconciliation reports; removal of legacy REST Bearer auth so the browser uses cookies and CSRF; Team Lead query-scope and malicious WebSocket Origin regression tests; append-only audit event model/service, request correlation middleware, admin/HR tenant-scoped read API, and integration with organization/membership/department/team/employee/task changes.

Audit retention is configurable per organization through a Company Admin/HR Admin API and a daily Compose worker; no policy means no pruning. PostgreSQL rejects raw event updates and deletes except during the explicit transactional retention prune. Role-gated CSV export supports organization-local date ranges and action filters and escapes spreadsheet formulas. Query-plan capture covers audit events, attendance, pending leave, timesheets, task report aggregation and review-turnaround lookup; large-tenant production evidence remains a deployment gate. A PostgreSQL plan on 20,000 synthetic transitions justified `task_rev_status_time_idx` for the latest-submission lookup. Automated regression tests cover audit event integration, append-only enforcement, export scope and retention. Generated OpenAPI schema is excluded by user request; the current API uses no external key. Production activity and remote push remain deferred.

## Phase 10 — UI/UX and dashboard improvement (100% complete)

Preserve current React/Vite workflows. The contextual module guide explains the current Overview, Projects, Inbox, Helpdesk, Announcements, Assets, Calendar, Employee, Reports, Attendance, Tasks, Approvals and Automation areas, adapts guidance by role, and offers an in-app next step. Task cards show assigned → accepted → in progress → review → approved and explain resubmission after requested changes. Tasks and Employee directory have scoped text/status filters. Core interaction tests and responsive CSS are in place. The production-built Nginx frontend and API proxy passed local browser journeys, and hosted Compose startup/health checks passed in GitHub Actions run #7.

## Phase 11 — Projects and advanced task management (complete)

The project foundation defines team-owned projects, task links and calculated progress. Managers can create/update milestones, add task prerequisites and define task checklists before acceptance. Employees see blockers, complete checklist items while working, and cannot submit until prerequisites/checklist rules pass. Managers can create, edit and remove team-scoped templates and assign tasks from copied template defaults/checklists. Changes are scoped and audited. Migrations: `projects.0001_initial`, `projects.0002_projectmilestone`, `tasks.0002_task_project`, `tasks.0003_taskdependency`, `tasks.0004_taskchecklistitem`, and `tasks.0005_tasktemplate_task_template_tasktemplatechecklistitem_and_more`.

## Phase 12 — Employee lifecycle and HR workflows (complete)

Managers and admins can send organization-specific, single-use invitations that expire in seven days; token hashes only are stored. Invitation acceptance verifies the invited email, activates new accounts, creates the role/membership/profile/team link and preserves existing accounts' passwords. Invitations can be cancelled or resent after a cooldown, and manager/team-lead scope is enforced. The existing verified-account onboarding path now requires managers with multiple teams to select the employee's team. HR Admins and Company Admins can save organization-scoped onboarding/offboarding checklist templates and copy their steps into employee checklists.

Browser-only attendance clock-in/out remains available. Managers see managed-team records; admins/HR see organization records. The manager view summarizes open/completed records and filters by employee and state. Server timestamps are used. Attendance corrections now use employee requests and manager review; approval updates the attendance record and the monthly summary reports scoped record counts, workdays and total manual time. Manual timesheets now have organization-scoped APIs and browser UI: employees log project/task time with dates, minutes and billable state, submit periods, managers approve or reject with a reason, employees can correct rejected sheets, and approved sheets lock. Shift patterns support start/end times, overnight shifts, breaks and weekdays; admins/HR configure them and management assigns effective-dated schedules within role scope. Monthly attendance reconciliation reports attended and missed scheduled days, scheduled minutes, actual tracked time and estimated shortfall/overtime using effective-dated assignments and configured weekdays/holidays. Leave types support organization-configured working weekdays and monthly accrual capped by an explicitly configured annual allowance; an organization holiday API excludes configured holidays from requested and used days. Accrual counts completed monthly anniversaries from the later of joining date and leave-year start. These rules remain disabled unless configured. HR/Admin can create reusable onboarding/offboarding checklist templates; employee ID cards can be printed; offboarding requires completion of required checklist steps, deactivates the employee and membership, records the timestamp and writes an audit event. Configure HR rules per organization; do not assume legal entitlements or convert activity monitoring into time records.

## Phase 13 — Collaboration modules (complete locally; provider credentials pending)

Tenant/team-scoped helpdesk tickets now support private PDF/JPEG/PNG attachments, authenticated downloads, configurable attachment retention, and idempotent SLA escalation reminders. Private employee PDFs have encrypted storage, organization-configured retention, and preview/execute prune commands. Team calendar supports weekly recurrence and revocable private ICS subscriptions plus an opt-in Google Calendar OAuth connection. Connected users can sync their visible WorkSphere events to their Google primary calendar; Google events are not imported. Gmail SMTP delivery and Google OAuth production flows remain dependent on Vercel credentials.

## Phase 14 — Performance and advanced analytics (complete locally)

Expanded operational reports include scoped overdue work, approval counts by day, on-time approval rate for tasks with deadlines, average manager review turnaround, and rework decisions. Review turnaround pairs each approval/rejection with the latest preceding employee submission. Authorized CSV, Excel and PDF exports use the same scope. Reports accept 7/30/90-day windows or inclusive custom dates in the organization timezone, with department, team, employee, project and task-status filters applied to API metrics and all exports. HR performance reviews support private drafts, sharing, employee acknowledgement, configurable 1–5 or unrated feedback, period validation and role/team scope. Goals support employee or manager creation, due dates, progress and completion. These remain work-based measures and feedback, not employee ranking or automated employment decisions.

## Phase 15 — Automation and optional AI (automation implemented; hosted execution configured)

Rules cover task events plus onboarding, offboarding, leave, document and asset events, with in-app, email, or combined actions. Executions are tenant-scoped and idempotent; email deliveries use a durable retryable outbox. Deadline automation also runs from a bearer-protected Vercel Cron endpoint every 15 minutes; the Compose worker retains its 60-second polling cadence. Email action delivery is not complete in production until SMTP credentials are configured. Management can enable, pause and archive rules while preserving execution history. Automation cannot approve work or run user-supplied code. No AI provider or API key was added.

Still open: live SMTP delivery verification and optional AI assistant work. Lead-time and overdue cadence are explicit rule values; no cadence is guessed by the system. Vercel Cron is configured, but its first hosted execution must be confirmed after deployment.

## Phase 16 — Enterprise verification (local checks complete; hosted checks partly open)

Added reusable role-based Playwright journeys and axe-core WCAG scans, PostgreSQL backup/restore checks, Redis integration checks, and hosted Compose CI. Those local/CI checks passed as recorded in the verification log. Production verification still needs signed-in role journeys, durable Redis-backed WebSockets, persistent encrypted file storage, SMTP, scheduled-job execution, database restore, telemetry/alerts, and load checks. These require production infrastructure and credentials beyond repository changes.

## Exit rule

Each milestone is complete only when its acceptance criteria, migrations, executable tests, and documentation are satisfied. Production readiness is separate from feature implementation.
