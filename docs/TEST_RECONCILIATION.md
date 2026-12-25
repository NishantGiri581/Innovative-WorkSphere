# Test Reconciliation

**Audit date:** 2026-12-24

## Current baseline and post-audit results

| Area | Previous verified baseline | Current after Phases 13/14 completion | Status |
|---|---:|---:|---|
| Django backend | 100 | 220 passed, 4 skipped | Full local suite includes new review/goal workflows, private ICS feeds, helpdesk attachment scope and retention. Four skips are PostgreSQL concurrency/live Redis tests in the SQLite run; the three new-domain suites separately passed on PostgreSQL. |
| React/Vite tests | 28 | 91 passed | `npm test -- --run` passed; includes manager/employee performance workflows, calendar subscription UI, helpdesk attachments and retention setting. |
| React/Vite production build | Passed | Passed | `npm run build` passed after Phases 13/14 additions. |
| Django system check | Passed | Passed | `python manage.py check`. |
| Migration drift | None | None | `python manage.py makemigrations --check --dry-run`. |
| Local audit migration | Not applicable | `audit.0001_initial` applied | SQLite backup created before migration at `/private/tmp/Innovative-WorkSphere-before-audit-migration.sqlite3`. |
| Project/task migrations | Not applicable | `projects.0001_initial`, `projects.0002_projectmilestone`, and `tasks.0002_task_project` through `tasks.0005_tasktemplate_task_template_tasktemplatechecklistitem_and_more` applied | Task-template migration backup: `/private/tmp/Innovative-WorkSphere-before-task-template-migration.sqlite3`; earlier backups are listed in `AI.md`. |
| Attendance migration | Not applicable | `attendance.0001_initial` applied | Pre-migration backup: `/private/tmp/Innovative-WorkSphere-before-attendance-migration.sqlite3`. |
| Timesheet migration | Not applicable | `attendance.0002_timesheet_timesheetentry_and_more` applied | Pre-migration backup: `/private/tmp/Innovative-WorkSphere-before-timesheets-migration.sqlite3`. |
| Leave workflow migration | Not applicable | `attendance.0003_leavetype_leaverequest_and_more` applied | Pre-migration backup: `/private/tmp/Innovative-WorkSphere-before-leave-workflows-migration.sqlite3`. |
| Attendance corrections migration | Not applicable | `attendance.0004_attendancecorrectionrequest` applied | Pre-migration backup: `/private/tmp/Innovative-WorkSphere-before-attendance-corrections-migration.sqlite3`. |
| Shift scheduling migration | Not applicable | `attendance.0005_shiftpattern_shiftassignment_and_more` applied | Pre-migration backup: `/private/tmp/Innovative-WorkSphere-before-shift-schedules-migration.sqlite3`. |
| Leave accrual/holiday migration | Not applicable | `attendance.0006_organizationholiday_leavetype_accrual_days_per_month_and_more` applied | Adds optional accrual fields and organization holiday dates; see the local backup entry in `AI.md`. |
| Helpdesk migration | Not applicable | `helpdesk.0001_initial` through `helpdesk.0004_ticketattachment_and_more` applied | Includes private attachments and configured attachment retention. Earlier migration backups are listed in `AI.md`. |
| Helpdesk SLA migration | Not applicable | `helpdesk.0002_supportticket_first_responded_at_and_more` applied | Pre-migration backup: `/private/tmp/Innovative-WorkSphere-before-helpdesk-sla-migration.sqlite3`. |
| Calendar migration | Not applicable | `team_calendar.0001_initial` applied | Pre-migration database backup: `/private/tmp/Innovative-WorkSphere-before-calendar-migration.sqlite3`. |
| Announcement migration | Not applicable | `announcements.0001_initial` applied | Pre-migration backup: `/private/tmp/Innovative-WorkSphere-before-announcements-migration.sqlite3`. |
| Asset migration | Not applicable | `assets.0001_initial` applied | Pre-migration backup: `/private/tmp/Innovative-WorkSphere-before-assets-migration.sqlite3`. |
| Employee documents migration | Not applicable | `employee_documents.0001_initial` applied | Pre-migration backup: `/private/tmp/Innovative-WorkSphere-before-employee-documents-migration.sqlite3`. |
| Performance/calendar migrations | Not applicable | `performance.0001_initial`, `team_calendar.0003_calendarfeedtoken` applied | Performance goals/reviews and private revocable ICS feed tokens. |
| Workflow automation migrations | Not applicable | `automation.0001_initial` through `automation.0005_alter_automationrule_trigger` applied locally | Source checkpoint: `/private/tmp/Innovative-WorkSphere-phase15-task-start-prechange.tar.gz`; database backup before latest migration: `/private/tmp/Innovative-WorkSphere-before-task-start-automation-migration.sqlite3`. |
| PostgreSQL/Redis/Compose | Earlier pass recorded in `AI.md` | PostgreSQL 18 backend suite and native Redis WebSocket/outbox integration passed locally; GitHub Actions run #7 passed Compose startup and service health | Local Docker CLI is unavailable. |
| Playwright / load / accessibility | Not run | Local journeys and scans | Reusable Playwright script covers Company Admin, manager and employee routes, task/report visibility, manager automation rule creation, employee invitation, timesheet submit/correction/approval/CSV export, employee leave request/manager approval, employee attendance correction/manager approval, and admin shift-pattern creation/assignment plus employee schedule visibility. Ten views passed axe-core WCAG 2.2 A/AA scans with zero violations. Health smoke: 120 requests / 12 workers, zero errors, p95 129.7 ms. |
| Dependency advisories | Not run | Partial | npm installation audited 104 packages with zero findings; a later explicit `npm audit` request could not resolve registry DNS. `pip-audit -r backend/requirements.txt` found Pillow 13.0.0 / CVE-2026-137940; patched 13.1.0 is listed by the vendor advisory but not yet available through the configured PyPI index. |
| PostgreSQL backup/restore | Historical CI/local proof | Local PostgreSQL 18 passed | Custom-format dump restored into a clean database; all 56 migration records and one disposable user row were present after restore. Temporary cluster was removed; dump artifact remains under `/private/tmp`. |
| Health and request correlation | Existing implementation | Passed locally | Health endpoint confirmed database connectivity; API responses include request correlation IDs. Production metrics aggregation and alert delivery require a selected host and remain deferred. |

## Historical backend count reconciliation

The counts in older `AI.md` milestones refer to different points in the repository history, not a single current baseline.

1. The recorded 99-test suite included 14 `DesktopApiTests` cases in `backend/work_sessions/tests.py`.
2. At desktop/work-session retirement, those 14 API/activity cases were intentionally removed with the retired APIs. Two tests were added to assert that the old routes return 404. Net change: `99 - 14 + 2 = 87`, matching the recorded post-retirement suite.
3. Manager employee onboarding added three API tests: successful profile/membership/team assignment, generated-code collision avoidance, and missing managed-team validation. That moved 87 to the observed 90-test baseline.
4. This audit makes the previously duplicated manager-scope method a distinct Team Lead scope test and adds one untrusted-WebSocket-Origin test and one REST Bearer-rejection test. The full suite ran and passed 93 tests.
5. The audit-event foundation adds six model/API tests and one request-correlation test. The post-audit suite passed 100 tests; project/task-link, progress-rollup, milestone, dependency, checklist and template work brought it to 118; manual attendance coverage brought it to 121; helpdesk coverage brings it to 124.

The duplicate method name was present before this audit and caused the first definition to be overwritten by Python. This is a coverage defect rather than a removed test used to lower a failing count. Renaming it preserves manager coverage and adds a distinct Team Lead regression case.

## Frontend count

The current frontend suite has 85 tests across the configured files. These include UI interactions, cookie-session restoration, refresh, logout and route/API integration, manager automation-rule creation and overdue cadence selection, project listing/creation, task assignment, progress rollups, milestones, dependencies, checklist create/update/remove and submission blocking, task-template create/update/delete/use, browser attendance workflows, requester/manager helpdesk flows and SLA policy UI, private-document role navigation, PDF upload/download API contracts, aggregate CSV/Excel/PDF report date/filter navigation, review turnaround/rework cards, manual timesheet correction/submission/manager review/export, leave policy/request/balance APIs, attendance correction review and monthly summary, and shift pattern/assignment APIs plus the management UI.

## Phase 4 production-style dashboard verification — 2026-12-23

- Served the built frontend through Nginx using the project CSP and same-origin Django API proxy. Dashboard HTML, `/api/v1/health/` proxy, and a bundled Poppins font returned HTTP 200.
- Playwright passed manager, employee, Company Admin and HR Admin dashboard journeys, task/report visibility, manager automation, employee invitation, timesheet/leave/attendance workflows and shift scheduling.
- Twelve WCAG 2.2 A/AA scans returned zero violations. Page exceptions: zero. Expected unauthenticated session/refresh probes returned 401. At 1280×640, sidebar content overflowed its viewport and the bottom Approvals navigation remained reachable by scrolling.
- E2E test-only CSP bypass was enabled solely for axe-core script injection; the production CSP response header was independently verified and the manager dashboard also loaded under normal CSP before the audit injection was attempted. E2E organizations and user accounts were removed after verification.

Phase 15 focused backend automation suite has 18 tests; the latest full backend suite passed 206 tests (3 skipped because PostgreSQL-only race tests and live Redis integration require those services). Frontend suite passed 85 tests after adding helpdesk SLA configuration/deadline coverage, and the production build passed. The deadline scheduler management command runs once locally or polls in Compose at 60-second intervals. Automation migrations `0001` through `0005` are applied locally. Deadline scan tests cover approaching windows, overdue repetition, closed-task exclusion, cadence validation and retry backoff; task-start tests cover manager notification delivery. No email or AI provider was configured.

## Verification limits

- Playwright browser verification covers the local production-built frontend; GitHub Actions run #7 verifies the hosted Compose container startup and service health. Full browser journeys remain local because the current Playwright fixture is not wired into hosted CI.
- Employee code allocation still has no multi-connection PostgreSQL race test. Task transition races are covered by the PostgreSQL-backed Phase 3 tests below.
- The local axe-core WCAG A/AA scan and bounded health load smoke are not a WCAG certification or production capacity benchmark.
- GitHub Actions run #7 passed on the isolated `codex/phase-7-container-smoke` branch.
- Docker Compose cannot be run directly in this local environment because the Docker CLI is not installed.
- Live loopback checks returned HTTP 200 for the Vite root, Django health endpoint, and frontend-to-API CSRF proxy; the unauthenticated projects route returned HTTP 401.

## Phase 09 and Phase 12 completion verification — 2026-12-24

- Full backend suite passed **213 tests, 1 skipped** against local PostgreSQL 18 using `--keepdb`. Django system checks passed. The skip is the opt-in live Redis integration test, which passed in the prior PostgreSQL + Redis run.
- Frontend suite passed **87/87** and `npm run build` passed.
- `manage.py check` passed and `makemigrations --check --dry-run` reported no changes.
- Playwright journey passed for manager, employee, Company Admin and HR Admin. The Admin flow verified audit export, employee ID card, reusable offboarding template, required checklist completion and employee access deactivation. Twelve accessibility scans reported zero violations, page errors were zero, and the 16 captured console errors were expected unauthenticated 401 probes.

## Phase 13 and Phase 14 completion verification — 2026-12-24

- Full backend suite passed **220 tests, 4 skipped** on the local SQLite test database. The focused performance, calendar-feed and helpdesk attachment suites passed **14/14** against PostgreSQL 18.
- Frontend suite passed **91/91** and production build passed.
- `manage.py check`, `makemigrations --check --dry-run`, local migration application and `git diff --check` passed.
- Playwright passed the role journey plus review creation, sharing, employee acknowledgement, goal creation and visibility. Fourteen accessibility scans reported zero violations and browser page errors were zero.
- Document retention/encryption and SLA reminder worker were present before this pass; verification added helpdesk attachment encryption/scope/retention and live revocable ICS subscriptions. Provider write-back and email invite delivery require an external calendar/mail provider and remain outside this local read-only sync scope.

## PostgreSQL and Phase 3 closure — 2026-12-23

- Added two independent-connection race tests: duplicate employee accept requests result in one committed transition and one HTTP-equivalent 409 conflict; simultaneous manager approve/reject requests result in one committed decision and one conflict.
- `DB_HOST=127.0.0.1 DB_PORT=55432 ... python manage.py test tasks`: **33 passed** against a disposable local PostgreSQL 18 cluster. Django system checks passed as part of the run.
- The first full PostgreSQL run identified invitation queries that selected a nullable joined team row for update. Changed the invitation lock scope to `of=("self",)`. Invitation tests then passed 9/9; the full backend suite passed **197/197** on the next clean PostgreSQL run.
- Hosted GitHub Actions was not run and no code was pushed.
- Full PostgreSQL + Redis suite: **202 passed** after adding the configurable audit-retention policy and its daily worker. The Redis integration case ran rather than skipping because `REDIS_URL` pointed to the disposable local service.
- The latest regular local full suite passed **206 tests, 3 skipped** after adding Phase 12 leave rules and Phase 13 helpdesk SLA fields; the two skips are PostgreSQL-only races and one is the opt-in live Redis integration in the SQLite run. Focused leave/helpdesk suites passed **12/12** after the final half-day/non-working-day edge case fix. Audit-retention dry-run and execution tests use the current DB UUID adapter and pass on SQLite too.
- Phase 7 real-Redis integration passed against the local Redis service: `REDIS_URL=redis://127.0.0.1:6389/0 python manage.py test notifications.test_redis_integration` (1/1). GitHub Actions run [#7](https://github.com/NishantGiri581/Innovative-WorkSphere/actions/runs/51388324311) passed all three jobs, including Compose build, Nginx validation, full-stack startup, web/API health, Redis `PING`, backend tests, and frontend tests/build. The first run exposed a backend healthcheck Host-header mismatch; the Compose healthcheck now uses the first configured `ALLOWED_HOSTS` value.
