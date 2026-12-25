# Phase Completion Task List

- [x] Fix PostgreSQL invitation query locking; pass invitation, task, and full backend suites on local PostgreSQL (197 passed).
- [x] Expand local Playwright and accessibility verification across shipped roles and modules (Company Admin, HR Admin, Manager, Employee; WCAG scans passed).
- [x] Verify Redis-backed notification delivery locally (real cookie-authenticated WebSocket/outbox test passed).
- [ ] Capture larger-tenant PostgreSQL plans on the deployment database; added `capture_query_plans` for representative audit, attendance, leave and timesheet queries, but the live database is unavailable here.
- [x] Add configurable audit-retention controls, a dry-run command, and daily Compose worker.
- [x] Implement configurable leave accrual/holiday/weekend policies; add employee lifecycle checklists separately.
- [x] Reconcile shifts and attendance; configured schedules and holidays feed informational overtime summaries.
- [x] Add guided onboarding/offboarding checklists with audited HR actions.
- [x] Add helpdesk SLA reminders and weekly calendar recurrence; external calendar provider sync remains deployment dependent.
- [x] Add private document retention/encryption support with managed deployment keys and legacy-file migration command.
- [ ] Add scoped HR reviews and goals.
- [ ] Expand safe automation triggers/actions with idempotency and audit coverage.
- [x] Complete available CI-equivalent checks and record deployment-dependent gates (GitHub Actions run #7 passed; production host remains Phase 8).
