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

## Phase 1 — Authentication and organisation management (complete locally)

Acceptance: custom user identity; secure login/token lifecycle; create/list/retrieve organisations; creator becomes company admin atomically; tenant membership controls visibility; migrations and cross-tenant API tests pass; backend runs locally; CI checks backend and frontend.

## Phase 2 — People and access control (complete locally)

Implemented: email-verified registration, verified-user membership management, employee profiles, departments, teams, manager assignment, pagination, employee search/status/department filters, atomic employee CSV import, role-scoped reads/writes, same-tenant reference validation, employee on/offboarding status linked to organization membership, and cross-tenant/employee privacy tests. Employees can register and verify an account before an admin adds them by email.

## Phase 3 — Tasks and approval (backend complete locally)

Implemented: manager assignment, employee accept/start/submit, evidence submission, manager approval/rejection, rejected-task resubmission, append-only transition history, atomic row-locked transitions, tenant/team/assignee authorization, and endpoint tests. Concurrency has transaction/row-lock handling but no multi-connection race test. PostgreSQL and remote CI execution remain unverified.

## Phase 4 — Web dashboards (implemented and locally tested)

Implemented React admin, manager, employee, and HR views backed by organization, membership, employee, and task APIs. Workspace summary values come from fetched records; loading, error, and empty states are present. Frontend tests and production build pass locally. A real browser DevTools runtime and remote GitHub CI run are unavailable.

## Phase 5 — Desktop foundation (implemented and locally tested)

The desktop app was removed. Employees and managers use the browser.

## Phase 6 — Desktop activity monitoring (removed)

The user does not want a desktop client. The PySide6 client, desktop bearer-token APIs, device registration, work-session APIs, and their database tables have been removed. Employees and managers use the browser task and team workflows.

## Phase 7 — Notifications, analytics, real time (in progress)

Implemented manager and employee task dashboards, due-date assignment, employee progress notifications, persisted task lifecycle messages, inbox/read actions, authenticated real-time delivery through private Channels groups, a transactional notification outbox with retrying background worker, polling fallback, and manager report date ranges (7/30/90 days) with daily task creation trends. Reports cover task progress only. Phase 7 backend/frontend functionality is locally tested; PostgreSQL-backed remote CI and live container delivery remain unverified.

## Phase 8 — Production readiness

Portable Dockerfiles and a Compose stack for PostgreSQL, Redis, Django/Daphne, React/Nginx, migrations/static files, and health checks are implemented. CI is configured to validate Compose, build the images without publishing/deploying them, and verify PostgreSQL dump/restore. The dump/restore flow and all backend tests passed against disposable local PostgreSQL/Redis services. Docker CLI/image validation and GitHub-hosted CI remain pending. Remaining: select a host/domain, configure trusted TLS and managed secrets, deploy and verify on that host, add release controls/deploy automation, backup encryption/retention and off-host restore drills, observability, and load benchmarks.

Production settings now redirect HTTPS by default when `DEBUG=False`, and startup rejects that redirect unless `TRUST_PROXY_SSL=True`. HSTS duration, subdomain, and preload options are explicit. The example keeps HSTS disabled until the eventual hostname and all applicable HTTPS routes have been verified.

## Exit rule

Each milestone is complete only when its acceptance criteria, migrations, executable tests, and documentation are satisfied. Production readiness is separate from feature implementation.
