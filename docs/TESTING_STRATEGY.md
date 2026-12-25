# Testing strategy

## Test layers

- Django unit tests for model/service invariants.
- DRF API tests for authentication, validation, permissions, tenant isolation, and state changes.
- PostgreSQL CI integration tests for migrations, constraints, and database behavior.
- Docker Compose validation and deployment image build in GitHub Actions; a public health endpoint test checks database readiness.
- React interaction tests and API-client contract tests for authenticated API paths and accessible loading/error/empty states.
- Playwright end-to-end tests for critical employee, manager, and admin journeys, with axe-core WCAG A/AA scans.
- Load and recovery tests before production readiness.

## TDD loop

For each behavior, add a test that fails against the current implementation, implement the smallest production change, confirm it passes, refactor, then run the relevant suite. Do not claim a check passed unless its command ran successfully.

## Security-critical cases

Cross-tenant employee/task access is denied; managers cannot reach unassigned teams; employees cannot approve their own tasks; desktop bearer/device/session endpoints remain unavailable; deactivated users cannot authenticate; concurrent task reviews cannot approve twice.

## Current state

No tests existed at the initial empty-directory baseline. The current baseline and retirement-related count changes are reconciled in `TEST_RECONCILIATION.md`; the latest complete result is also recorded in `AI.md`. CI is configured for backend checks/migrations/tests, frontend tests/production build, plus Compose validation and image builds. This audit did not push or trigger a remote workflow.


## Web client

- `cd frontend && npm ci && npm test` runs React interaction and API-client contract tests.
- `cd frontend && npm run build` verifies the production bundle.
- The local suite checks sign-in, organization loading, role-gated navigation, task actions, API authorization headers, and membership creation payloads.
- React interaction tests cover manager employee onboarding and role-gated navigation. The latest local frontend tests and build are recorded in `TEST_RECONCILIATION.md`.
- `python verification/browser_e2e.py` creates disposable records and verifies Company Admin, manager, employee, task visibility, report export links, accessible control names and axe-core WCAG 2.2 A/AA rules. It requires the optional Playwright package, its Chromium browser, the running local app and `frontend/node_modules/axe-core`.
- `python verification/load_smoke.py` performs a bounded, read-only concurrent health-endpoint smoke. It is not a capacity benchmark.
- Local PostgreSQL 18 `pg_dump` / `pg_restore` verification restored 56 migration records and a disposable test user. The GitHub-hosted CI workflow itself was not run or pushed.

## Browser-only retirement coverage

- `cd backend && python manage.py test work_sessions.test_retirement accounts.test_cookie_auth` verifies desktop bearer/device/work-session routes are unavailable and browser cookie authentication remains active.
- `cd backend && python manage.py makemigrations --check --dry-run` verifies the retirement migrations match the remaining model state.

## Analytics and notifications

- `cd backend && python manage.py test analytics tasks` verifies team-scoped reports, notification creation, inbox reads, and recipient isolation.
- `cd backend && python manage.py test notifications.test_consumers` verifies JWT and active-membership enforcement and delivers persisted notifications to the recipient's private WebSocket group.
- `cd backend && python manage.py test accounts.test_deployment_security` verifies HTTPS redirect defaults, trusted proxy requirements, and explicit HSTS configuration parsing without relying on the caller's environment.
- PostgreSQL CI creates a custom-format `pg_dump`, restores it into a fresh database with `pg_restore`, and verifies restored migration records.
- `cd backend && python manage.py test notifications.test_outbox` verifies transactional delivery intent, duplicate suppression, worker dispatch, exponential retry, and expired lease recovery.
- `cd backend && python manage.py test automation` verifies rule validation, tenant/team/role scope, event execution idempotency, disabled rules, preserved execution history on archive, deadline windows, overdue cadence and retry backoff.
- `cd backend && python manage.py run_task_deadline_automation` runs one local deadline scan; Compose runs the same command with `--poll-interval 60`.
- Frontend interaction tests verify task-only manager reports, inbox/mark-read API integration, and live notification rendering. WebSocket disconnection falls back to inbox polling.
- Manager/employee dashboard interaction tests verify employee-grouped workload, personal task-state summaries, task assignment with due date, visible completion evidence before review, and the existing task workflow controls.
- Analytics tests verify 7/30/90-day and custom inclusive date validation, organization-timezone boundaries, daily trends, department/team/employee/project/status filters, manager scope, employee self scope and date-range/API integration.
- Analytics export tests verify CSV headers, date/filter propagation, manager team scope, Company Admin organization scope, employee export denial and exclusion of task titles/emails/free text. Browser report controls use same-origin cookie authentication.
- Review-metric tests verify decision-window selection, latest submission pairing across resubmissions, average turnaround, rejected-decision rework counts, and exclusion of tasks outside the caller's scope. UI tests verify the manager summary cards.
- Excel export tests verify workbook ZIP/XML structure, scoped report contents and management-only authorization; frontend tests verify date/filter propagation to both CSV and Excel links.
- PDF export tests verify the PDF signature/content type, report content, shared filter scope and management-only authorization; frontend tests verify the selected filters reach the PDF link.
