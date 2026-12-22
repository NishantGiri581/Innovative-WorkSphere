# Testing strategy

## Test layers

- Django unit tests for model/service invariants.
- DRF API tests for authentication, validation, permissions, tenant isolation, and state changes.
- PostgreSQL CI integration tests for migrations, constraints, and database behavior.
- Docker Compose validation and deployment image build in GitHub Actions; a public health endpoint test checks database readiness.
- React interaction tests and API-client contract tests for authenticated API paths and accessible loading/error/empty states.
- Playwright end-to-end tests for critical employee, manager, and admin journeys.
- Desktop adapter and offline-sync tests on each supported operating system before compatibility claims.
- Desktop queue tests verify ciphertext secrecy, tamper detection, missing-key failure, duplicate suppression, acknowledgement deletion, and exponential retry delay.
- Load and recovery tests before production readiness.

## TDD loop

For each behavior, add a test that fails against the current implementation, implement the smallest production change, confirm it passes, refactor, then run the relevant suite. Do not claim a check passed unless its command ran successfully.

## Security-critical cases

Cross-tenant employee/task access is denied; managers cannot reach unassigned teams; employees cannot approve their own tasks; duplicate sync events are idempotent; deactivated users and revoked devices cannot authenticate; concurrent task reviews cannot approve twice; missing monitoring permission is shown as unavailable.

## Current state

No tests existed at baseline. Exact test commands and outcomes are logged in `AI.md` after each milestone. CI is configured for backend checks/migrations/tests, frontend tests/production build, desktop tests on Linux, Windows, and macOS, plus Compose validation and image builds. Remote workflow execution has not been verified in this environment.


## Web client

- `cd frontend && npm ci && npm test` runs React interaction and API-client contract tests.
- `cd frontend && npm run build` verifies the production bundle.
- The local suite checks sign-in, organization loading, role-gated navigation, task actions, API authorization headers, and membership creation payloads.
- A local HTTP smoke test confirmed the Vite page is served and the `/api` proxy reaches Django (401 without credentials). Browser DevTools smoke tests and PostgreSQL-backed remote workflow execution remain pending because this session has no browser DevTools runtime or working GitHub OAuth/CLI connection.

## Desktop client

- `QT_QPA_PLATFORM=offscreen python -m unittest discover -s desktop/tests -v` covers metadata sanitization, visible opt-in, API requests, encrypted queue integrity, acknowledgements, retries, and session grouping.
- `cd backend && python manage.py test work_sessions` covers device revocation, tenant/session scope, event validation, idempotency, and employee activity history.
- Native OS permission dialogs and collection behavior require a desktop session on the target operating system; the current runtime has no display.
- macOS host preflight can verify adapter selection, permission status, and API availability without collecting current-user activity. A real capture smoke test requires an explicitly opted-in employee and an active work session; Windows, X11, and Wayland checks require those native environments.

## Analytics and notifications

- `cd backend && python manage.py test analytics tasks` verifies team-scoped reports, notification creation, inbox reads, and recipient isolation.
- `cd backend && python manage.py test notifications.test_consumers` verifies JWT and active-membership enforcement and delivers persisted notifications to the recipient's private WebSocket group.
- `cd backend && python manage.py test accounts.test_deployment_security` verifies HTTPS redirect defaults, trusted proxy requirements, and explicit HSTS configuration parsing without relying on the caller's environment.
- PostgreSQL CI creates a custom-format `pg_dump`, restores it into a fresh database with `pg_restore`, and verifies restored migration records.
- `cd backend && python manage.py test notifications.test_outbox` verifies transactional delivery intent, duplicate suppression, worker dispatch, exponential retry, and expired lease recovery.
- Frontend interaction tests verify manager reports, inbox/mark-read API integration, and live notification rendering. WebSocket disconnection falls back to inbox polling.
- Manager/employee dashboard interaction tests verify employee-grouped workload, personal task-state summaries, task assignment with due date, visible completion evidence before review, and the existing task workflow controls.
- Analytics tests verify 7/30/90-day period validation, date-scoped summaries, daily task trend output, manager team scope, employee self scope, and date-range selector/API integration.
