# Current completion gates

Local phases 1–7 and 9–15 are implemented. Phase 8 and hosted Phase 16 retain infrastructure-dependent operations. Vercel Cron and Google Calendar sync are configured in code; provider delivery and hosted runtime checks remain pending credentials/deployment.

## Completed in this repository

- [x] Core accounts, role/tenant permissions, employee lifecycle, projects, tasks, attendance, leave, reviews, helpdesk, documents, calendar, assets, announcements, reporting, audit, and task automation.
- [x] Responsive React workspace and role-oriented dashboards.
- [x] Vercel multi-service configuration with backend/frontend routing.
- [x] GitHub `main` is connected to Vercel automatic production deployments.
- [x] Production frontend and backend database health endpoint returned HTTP 200 on 2026-12-26.
- [x] Local PostgreSQL, Redis, browser, accessibility, and Compose CI checks recorded in the verification documentation.
- [x] Deployment and roadmap docs now distinguish hosted API health from full production readiness.
- [x] Automation supports onboarding, leave, document, asset, and offboarding events with in-app/email actions and a retryable email outbox.
- [x] Vercel Cron bearer-protected scheduled endpoint is configured for deadline, helpdesk, notification, and automation-email work.
- [x] Google Calendar OAuth and user-triggered one-way WorkSphere-to-Google sync are implemented; credentials are still required for live use.

## Remaining production gates

- [ ] Configure a managed Redis endpoint for cross-instance Channels delivery; remove reliance on the in-memory channel layer.
- [ ] Configure Gmail SMTP credentials and sender identity; verify invitations, password reset, and automation email delivery.
- [ ] Move encrypted employee documents from local filesystem storage to a durable object store and verify read/write/delete plus backup restore.
- [ ] Confirm Vercel Cron executions and verify notification, deadline, helpdesk SLA, attachment retention, and automation-email jobs against production.
- [ ] Configure encrypted off-host PostgreSQL backups, retention, and a successful production restore drill.
- [ ] Run signed-in role journeys, WebSocket checks, document persistence checks, and representative load checks against the hosted production environment.
- [ ] Configure production logs, alerts, and an incident/rollback owner.
- [ ] Set Google OAuth client ID/secret and Gmail SMTP values in Vercel; test the calendar sync and outbound mail flows.
- [ ] Configure durable encrypted object storage and managed Redis, then verify production files and cross-instance WebSockets.
- [ ] Configure an approved AI model/runtime only if that feature is wanted.
