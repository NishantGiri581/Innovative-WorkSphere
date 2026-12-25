# Current State Audit

**Audit date:** 2026-12-23
**Repository:** `/Users/nishantgiri/Desktop/Innovative-WorkSphere`
**Branch:** `main`
**Scope:** source, documentation, migrations, authentication, tenant and role boundaries, tests, CI and local deployment configuration.

## Checkpoint and working tree

- The tree had pre-existing uncommitted edits before this audit, including browser-only retirement changes, manager employee onboarding, and documentation updates. Those edits were preserved.
- A local source checkpoint was created at `/private/tmp/Innovative-WorkSphere-phase09-audit-prechange.tar.gz`. It excludes `.git`, virtual environments, dependencies/build output, environment files, local SQLite/database files, and common private-key formats.
- No remote commands, production services, or production databases were used.

## Repository findings

- This is an independent Git repository on `main`, with `origin` set to `https://github.com/NishantGiri581/Innovative-WorkSphere.git`. The current working tree is not clean; the audit does not reset or discard those edits.
- The implementation is a Django modular monolith (`accounts`, `organizations`, `people`, `projects`, `tasks`, `analytics`, `notifications`) and a React/Vite browser application. PostgreSQL/Redis Compose and CI configuration exist.
- Desktop UI, device-registration/session APIs, event-ingestion code, and desktop CI are absent from the active source. `work_sessions` remains installed solely to apply historical removal migrations. Its migration history is retained.
- Employee and manager workflows currently cover organization membership, employee/team records, task assignment and review, task evidence/history, task reports, inbox notifications, WebSocket push, and an asynchronous notification outbox worker.
- The manager employee onboarding path creates/reuses a verified employee membership, generates an organization-unique employee code, and assigns the profile to a team managed by that manager.
- The Phase 12 invitation slice adds hashed single-use invitation tokens, role and team assignment, expiry, cooldown/throttled resend, cancellation, and atomic new/existing-account acceptance. Managers with multiple teams must select the target team for existing verified-account onboarding.

## Findings

### Critical

None verified in the reviewed paths.

### High

None verified in the reviewed authentication, tenant-scoping, task workflow, and WebSocket paths. This is a source and automated-test review, not an external penetration test.

### Medium

1. **Legacy REST Bearer authentication contradicted the browser-only contract — resolved.**
   - Evidence: `REST_FRAMEWORK.DEFAULT_AUTHENTICATION_CLASSES` included SimpleJWT `JWTAuthentication`; a minted Bearer token retrieved an organization list (HTTP 200) despite the browser now using HttpOnly cookies.
   - Impact: stale or separately obtained access tokens could continue to authenticate REST requests outside the intended cookie flow.
   - Fix: removed global Bearer authentication; cookie JWT and Django session authentication remain. Added a regression test requiring a Bearer-only API call to receive 401.

2. **Duplicate test method name silently overwrote manager-scope coverage — resolved.**
   - Evidence: `PeopleApiTests` defined `test_manager_only_sees_employees_on_their_managed_teams` twice. Python retained only the latter method.
   - Impact: the apparent duplicate did not add coverage and Team Lead query scope had no direct test.
   - Fix: converted the earlier copy into a separate Team Lead managed-team scope test.

3. **Business audit event foundation needs database-level protection and export — addressed for PostgreSQL.**
   - Evidence: the `audit` app records organization/membership, department/team, employee/status, task/project, attendance/leave/timesheet/shift, helpdesk, calendar, announcements, assets, private document upload/download/deletion, and automation changes. Company Admin/HR Admin have tenant-scoped event and retention APIs. Organization retention is configurable; no policy means no automatic pruning. Private text, evidence, uploaded filenames and review comments are excluded from event metadata.
   - Impact: covered actions are traceable, exportable and protected from direct database edits on PostgreSQL. SQLite has no matching trigger guard.
   - Fix: PostgreSQL migration installs update/delete guards with an explicit transaction-local retention-prune exception; HR/Admin receive a filtered formula-safe CSV export. Retention remains disabled until configured per organization.

4. **Generated OpenAPI schema is not included — intentionally out of scope.**
   - Evidence: no schema package or schema route is configured.
   - Scope: the user asked to defer OpenAPI; current local Django APIs use no external API key or provider.

5. **Several enterprise modules in the master prompt are not started — product scope open.**
   - Initial audit evidence (before the Phase 12 attendance slice): attendance, leaves, timesheets, performance, private documents, communication, calendar, helpdesk, assets, automation, AI assistant, and platform-admin apps/routes were not installed. Projects were implemented as a partial team-project and task-association foundation.
   - Impact: the product remains an employee/task workflow MVP rather than the full enterprise suite in the prompt.
   - Recommended fix: implement one approved domain at a time; sensitive HR policies need owner-defined rules before implementation.

### Low

1. **Architecture and historical project docs have inconsistent naming/status wording — in progress.** Existing files are retained and this audit adds current-state references rather than creating a duplicate architecture file. Remaining stale statements are called out in `TEST_RECONCILIATION.md` and the roadmap.
2. **Full production-scale browser, accessibility, and load verification remain open.** Local Playwright journeys for admin, manager and employee roles and axe-core WCAG 2.2 A/AA scans now pass; the bounded health smoke had no errors. No production-scale capacity benchmark or deployment-host browser run was done.

## Security/control verification

- REST API reads/writes resolve active organization membership through scoped mixins and querysets.
- Manager employee/task visibility is constrained to teams they manage; employee access is self-scoped.
- Browser login/refresh/logout use HttpOnly cookies and CSRF; the browser client does not store JWTs in Web Storage.
- WebSocket authentication reads the access cookie, checks active user and organization membership, requires the application subprotocol, and is wrapped by `AllowedHostsOriginValidator`.
- Legacy desktop login/refresh and device/work-session/activity routes are tested as unavailable.
- Password reset request response is generic and rate-limited; login and registration are also throttled.
- Production settings require explicit secret/hosts, HTTPS redirect proxy configuration, Redis, and SMTP settings. HSTS remains opt-in until a real domain is configured.

## Query and index review

- Generic DRF list views inherit page-number pagination at 20 rows. The timesheet GET endpoint now uses that paginator too; the existing frontend loader follows `next` links, preserving the complete workspace list while bounding each API response. The CSV export intentionally includes all scoped records and prefetches entries.
- Task list paths load task relations and checklist/submission data with `select_related`/`prefetch_related`; project summaries aggregate task counts in SQL. Audit reads have organization/created-time and organization/action indexes. Other reviewed module list paths generally constrain by organization/team and use the foreign-key indexes Django creates.
- Added `task_rev_status_time_idx` on `(task_id, to_status, created_at DESC)` after PostgreSQL `EXPLAIN (ANALYZE, BUFFERS)` on a disposable dataset of 20,000 transitions showed the latest-submission correlated lookup doing a bitmap heap scan plus top-N sort 12,000 times. With the index, PostgreSQL used an index-only scan with the status/time conditions in the index and no per-row sort; the observed query run fell from 80.1 ms to 35.5 ms. This synthetic result justifies the index shape but is not a production-scale benchmark.
- Local SQLite functional checks do not establish PostgreSQL plan quality. Larger-tenant plans for task reports, timesheet list/export and attendance month summary remain to be captured before claiming capacity. The timesheet list pagination change is compatible with the existing frontend loader; no client contract update was needed.

## Verification

### Baseline before audit implementation

- `cd backend && python manage.py test`: 90 passed.
- `cd backend && python manage.py check`: passed.
- `cd backend && python manage.py makemigrations --check --dry-run`: no changes detected.
- `cd frontend && npm test`: 24 passed.
- `cd frontend && npm run build`: passed.
- `docker compose version`: unavailable (`docker: command not found`). Compose YAML could not be CLI-validated here.

### Audit fixes and focused regression checks

- RED confirmed the new Bearer-only API test failed because the request returned HTTP 200; removing global `JWTAuthentication` made it pass with HTTP 401.
- Cookie-only API-client tests initially failed because the client sent Bearer headers and omitted CSRF on writes; updated cookie/CSRF behavior passed the focused frontend API suite.
- Team Lead scoping and malicious WebSocket Origin regression tests passed against the existing team scope and `AllowedHostsOriginValidator`.
- Audit event model/authorization and organization, membership, employee, team and task event integration tests passed in focused runs; correlation-ID test passed after middleware was added.
- Full post-change verification is recorded in `TEST_RECONCILIATION.md`.

### Post-audit and Phase 11/12 verification

- Before project work, the backend full suite passed 100 tests and the frontend suite passed 28 tests; the production build passed.
- After Phase 11 project/task integration, progress rollups, milestones, dependencies, checklists and templates, backend full suite passed 118 tests, frontend suite passed 46 tests, and the production build passed. Django system check passed and migration drift check reported no changes.
- Local SQLite has `audit.0001_initial`, `projects.0001_initial`, `projects.0002_projectmilestone`, and `tasks.0002_task_project` through `tasks.0005_tasktemplate_task_template_tasktemplatechecklistitem_and_more` applied. Migration backups are documented in `AI.md`.
- Current Phase 16 Playwright, axe-core, PostgreSQL + Redis backend tests, local backup/restore and health-smoke results are recorded in `TEST_RECONCILIATION.md`; Docker-hosted and production-scale checks were not run.
- Current local browser/API loopback health is recorded in `TEST_RECONCILIATION.md`.
- Phase 12 now includes employee-initiated browser clock-in/out, manager managed-team attendance visibility, open/completed summaries, employee/state filters and tenant-scoped history. `attendance.0001_initial` is applied locally; attendance adds no device data. Full backend/frontend suites pass 121/49, and the frontend build passes.
- Phase 12 invitations add `organizations.0002_organizationinvitation`; token hashes and one-open-invite-per-organization/email are enforced. Manager team selection is explicit for multi-team onboarding.
- Phase 12 manual timesheets add `attendance.0002_timesheet_timesheetentry_and_more`: employees enter project/task hours and billable state, submit, correct rejected sheets and resubmit; scoped managers approve/reject, approved sheets lock, and CSV export follows caller scope.
- Configurable leave types, requests, balances, cancellation and scoped reviews use `attendance.0003_leavetype_leaverequest_and_more`. Employee attendance correction requests, manager approval and monthly summaries use `attendance.0004_attendancecorrectionrequest`. Current aggregate test results are in `TEST_RECONCILIATION.md`.
- Shift patterns and effective-dated assignments use `attendance.0005_shiftpattern_shiftassignment_and_more`: Admin/HR configure patterns; managers/team leads assign within managed teams; employees see their own schedule. `attendance.0006_organizationholiday_leavetype_accrual_days_per_month_and_more` adds org holiday dates, leave-type working weekdays and optional monthly accrual capped by an explicit annual allowance. Monthly informational reconciliation now compares scheduled and recorded days, with estimated shortfall/overtime; it does not calculate payroll. Lifecycle templates, printable ID cards and required-step-gated employee deactivation are complete.
- Phase 13 helpdesk includes requester/team/organization-scoped tickets, replies and private attachments. Ticket/reply text and file content are excluded from audit metadata. Configurable SLA deadlines, idempotent escalation reminders and optional attachment retention/pruning are implemented. `helpdesk.0004_ticketattachment_and_more` is applied locally.
- Phase 13/14 slices add shared team calendar, organization announcements, team asset inventory/assignment and scoped overdue/completion analytics. `team_calendar.0001_initial`, `announcements.0001_initial` and `assets.0001_initial` are applied locally. At that checkpoint, suites passed 134 backend and 58 frontend tests, and the production build passed.
- Phase 13 private employee PDFs use encrypted private storage, organization retention policy, and encrypt/prune commands. Team calendar supports bounded recurrence and revocable, role-scoped live ICS subscription feeds; external provider write-back is not configured.
- Phase 14 includes scoped performance goals, private review drafts, management sharing, employee acknowledgement and progress tracking. `performance.0001_initial` is applied locally.
- Phase 16 browser coverage includes Company Admin, HR Admin, manager and employee; 14 accessibility scans report zero violations and page errors. Current test counts and known external/deployment limits are in `docs/TEST_RECONCILIATION.md`.

## Boundaries and remaining work

- No production deployment, push, release, cloud provisioning, or production database access occurred.
- PostgreSQL 18 and native Redis integration were re-verified locally; Docker-backed verification is unavailable on this host.
- Phase 09 now has organization-configurable audit retention and a daily dry-run-safe worker. Static query/index review is recorded above; representative PostgreSQL plan capture and evidence-backed index decisions remain open. Timesheets paginate at the API layer. Phase 16 local browser/security verification passed; production-host checks remain deferred. Generated OpenAPI is excluded by user request.
- Phase 09 includes `python manage.py capture_query_plans <organization-uuid>` for audit, attendance, pending leave, timesheet, task report aggregation and review-turnaround queries. It requires a PostgreSQL database; large-tenant production plans remain a deployment gate.
- Phase 12 includes HR onboarding/offboarding templates, printable ID cards, completion-gated access deactivation with audit events, and informational shift attendance reconciliation using effective-dated assignments, configured working days and holidays. These summaries do not calculate payroll.
- Phase 13 now includes helpdesk attachments/retention, SLA reminder delivery, bounded weekly calendar recurrence, encrypted private documents and revocable ICS subscription sync. ICS is read-only; external provider write-back and email invitations remain dependent on configured provider/mail services.
