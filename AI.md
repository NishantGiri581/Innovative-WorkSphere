# Innovative WorkSphere — Project Memory

## Objective

Build a secure, multi-tenant employee management and task workflow system. Managers track work through assigned tasks, progress, evidence, and review. Do not monitor employee devices or collect app usage, window titles, idle time, keystrokes, screenshots, or clipboard data. Task completion requires an authorised manager's approval.

## Current architecture

The target is a browser-only modular monolith: Django REST API, React/Vite web app, PostgreSQL, Redis-backed Django Channels, and a database notification outbox worker. Managers and employees use the browser. Do not add a desktop client or device-monitoring services.

## Current stack decision

- Backend: Python, Django, Django REST Framework, PostgreSQL.
- Web: React and Vite. The current client uses plain CSS, Fetch, and the History-free workspace navigation; build and API base URL are configured through Vite.
- CI: GitHub Actions runs Django checks/tests and frontend tests/production build. Production deployment must be gated by explicit approval.
- Development database: SQLite may be used for local tests; PostgreSQL is the CI and production target.

## Implemented modules

- No application code existed at initial inspection on 2026-12-22.
- Initial audit, architecture, database, API, security, test, deployment, and roadmap documents have been added.
- Phase 1 backend foundation: email-based UUID user, password validation, JWT obtain/refresh with rotation/blacklist, authenticated logout that only revokes the caller's token, organization registration/create/list/detail, company-admin membership, IANA timezone validation, and paginated tenant-scoped reads.
- Authentication also includes email verification, rate-limited login/registration/password-reset requests, generic password-reset responses to prevent account enumeration, and password reset that invalidates outstanding refresh tokens.
- Database migrations exist for accounts and organizations. Organization creation and first admin membership use a database transaction.
- Phase 2 backend foundation: UUID employee profiles, departments, teams, team memberships, organization-scoped APIs, employee directory privacy, manager team scope, HR/admin write permissions, uniqueness constraints, and transactional organization-membership activation/deactivation with employee status changes.
- Phase 2 includes email-verified account signup, role-controlled organization membership add/update, employee profile CRUD, department/team management, manager-scoped directory access, employee status and membership transitions, CSV import, search, status/department filters, and pagination.
- Phase 3 task backend: assigned employee accept/start/submit flow, evidence submissions, manager approval/rejection and resubmission, append-only status history, tenant/team access scope, and self-approval protection.
- Phase 4 web client: real JWT sign-in/refresh/logout, organization onboarding/switching, role-scoped people/tasks/approvals views, live counts, task assignment/submission/review, and membership/profile creation. Loading, error, and empty states are present.
- Desktop client and its backend device/work-session features have been removed at the user's direction. Browser is the only user client; do not restore desktop bearer APIs or device/session tables.
- Phase 7: manager/team-scoped 7/30/90-day analytics API and Reports view with daily task trends; persisted assignment/progress/submission/review notifications; a transactional delivery outbox and retrying worker; authenticated inbox/read APIs; JWT-authenticated Channels delivery; and polling fallback.
- Manager dashboard groups employees' work, shows counts/states/due dates and submitted evidence for review, and supports task assignment with a deadline. Employee dashboard shows personal task progress, assigned work, evidence submission, and review outcomes.
- CI includes frontend/backend tests, PostgreSQL/Redis services, and is configured to validate Compose and build deployment images. Remote GitHub execution remains blocked by the connector OAuth callback error and invalid local CLI auth.

## Pending modules

1. Select a production host/domain and trusted TLS proxy, configure deployment secrets, then validate the Compose stack on that target.
2. Add release controls, observability, security review, load testing, and backup/restore verification before production acceptance.

## Business and security rules

- Tenant-owned data is always queried through the authenticated user's organisation membership.
- User-supplied organisation IDs are never trusted without membership checks.
- Task submitters cannot approve their own tasks; final approval is manager-authorised.
- Employee device activity telemetry is out of scope. No app usage, idle time, keylogging, screenshots, clipboard, or private message contents.
- Secrets and local databases are excluded from version control.
- Migrations are required for schema changes; no production table edits by hand.

## Milestone log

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
- Added backend API and frontend interaction tests. Full backend suite now passes 80 tests; frontend suite passes 20 tests and the production build succeeds.

## Next step

Phase 7 reports support 7/30/90-day ranges and daily task creation trends; notifications use a transactional outbox and retrying background worker. Desktop activity monitoring has since been removed. Remaining deployment work is selecting a production host/domain and configuring a trusted TLS proxy and secrets. Docker is unavailable locally, so the worker container has not been built or run here.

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
