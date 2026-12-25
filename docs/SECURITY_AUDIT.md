# Security Audit

**Date:** 2026-12-23
**Scope:** source review and executable tests for browser authentication, organization scope, role scope, task workflow, notification WebSockets, Phase 16 browser journeys and dependency advisories. This is not a penetration test or legal/privacy certification.

## Controls verified

| Control | Evidence | Status |
|---|---|---|
| Password hashing and validation | Django custom user; configured password validators; registration/reset tests | Implemented |
| Account verification | Registration creates inactive account; expiring verification token activates it | Implemented |
| Login/reset throttling | Scoped DRF rate settings and authentication throttle tests | Implemented |
| Generic reset response | Unknown account receives same success response; reset invalidates outstanding refresh tokens | Implemented |
| Browser authentication | HttpOnly, SameSite=Lax JWT cookies; Secure outside debug; cookie refresh rotation | Implemented |
| CSRF | Login and unsafe cookie-authenticated REST calls require CSRF; local origins are debug-only | Implemented |
| No JWT Web Storage | API client stores only an in-memory session marker and CSRF token | Implemented |
| No legacy REST Bearer auth | Global SimpleJWT Bearer authenticator removed in Phase 09; regression test rejects Bearer-only request | Implemented |
| Tenant membership checks | Organization scoped mixins, membership querysets, tenant foreign keys, and cross-org tests | Implemented for current modules |
| CSV report exports | Active membership and management-role check; admin organization scope and manager team scope; output contains aggregate counts, dates and constant labels only | Implemented and tested |
| CSV/Excel/PDF report exports | Same membership, role and task-scope checks on all formats; exports contain aggregate metrics only | Implemented and tested |
| Employee/task object scope | Employees see own records; manager/team lead scope uses managed teams; task action rules validate assignee/manager | Implemented for current modules |
| Self-approval prevention | Task transition service and endpoint tests | Implemented |
| WebSocket authentication | Access cookie only; active user and active organization membership required; route is behind `AllowedHostsOriginValidator`; required subprotocol; bearer subprotocol rejected | Implemented |
| Automation rule access | Management-only API; manager/team lead rules are restricted to teams they manage; notification recipients must be active organization members; rule writes/retries are rate-limited; duplicate source events have a database constraint | Implemented for current task-event slice |
| Invitation token and role scope | SHA-256 token digest only; seven-day expiry; cancellation/resend invalidation; resend cooldown/throttling; manager-team queryset scope; HR cannot invite Company Admin | Implemented and tested |
| Desktop / monitoring retirement | Routes tested 404; active model/service/client code removed; removal migrations retained | Implemented |
| Production transport configuration | HTTPS redirect default, trusted proxy guard, explicit allowed hosts, secure cookies; HSTS configurable | Implemented in configuration; no production target verified |
| Secrets in repo | `.env` ignored; example uses blank deployment secrets; local DB excluded from checkpoint | Verified for reviewed paths |

## Findings

### Medium — legacy REST Bearer authentication

- **Evidence:** before the fix, a valid `Authorization: Bearer ...` header authenticated an organization-list request (200), although the only active browser client uses HttpOnly cookies.
- **Affected files:** `backend/config/settings.py`, `backend/accounts/test_cookie_auth.py`, `frontend/src/api.js`, `frontend/src/api.test.js`.
- **Impact:** stale tokens or tokens copied from cookie state could be replayed through a non-browser Bearer path, contrary to the browser-only contract.
- **Resolution:** removed global `JWTAuthentication`; removed Authorization header generation; all unsafe API calls now prepare/send CSRF and include cookies. A regression test checks Bearer-only access is 401.
- **Verification:** focused backend test and frontend API tests passed; complete post-change suite is recorded in `TEST_RECONCILIATION.md`.

### Medium — business audit storage controls

- **Evidence:** the `audit` app records organization/membership, department/team, employee/status, task/project, attendance/leave/timesheet/shift, helpdesk, calendar, announcements, assets, private document upload/download/deletion, and automation events. Events are tenant-scoped, application-level append-only, and readable only by Company Admin/HR Admin.
- **Impact:** covered actions are traceable; PostgreSQL now rejects direct event updates/deletes, and HR/Admin can export filtered CSV records.
- **Status:** addressed for PostgreSQL. Organization-configurable retention has no-prune behavior until configured and a daily worker; the prune command sets a transaction-local exception for deletion. SQLite has no equivalent trigger. Choose each organization's retention period before enabling deletion. Do not log tokens, passwords, private message content or unnecessary HR data.

### Medium — role catalog does not cover the target prompt

- **Evidence:** organization roles are Company Admin, HR Admin, Manager, Team Lead and Employee. Auditor, Department Head and Platform Super Admin do not exist.
- **Impact:** the broader role matrix and permissions are not delivered.
- **Status:** open; no role expansion was attempted during this audit because platform-admin trust and auditor access rules need explicit design.

### Low — security verification is not end-to-end or external

- Local Playwright journeys cover Company Admin, manager and employee, including manager automation-rule creation. axe-core WCAG 2.2 A/AA reported zero violations across manager Overview, Reports, Automation, employee Overview and admin Overview; a read-only 120-request health smoke reported zero errors. These are local checks, not a penetration or production capacity test.
- npm installation audit reported zero vulnerabilities across 104 frontend packages. `pip-audit` found one low advisory, CVE-2026-137940, in Pillow 13.0.0 brought in by ReportLab. The [vendor advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) lists 13.1.0 as patched, but the configured package index currently offers only 13.0.0. The advisory requires ImageMath division/modulo over a crafted TIFF; WorkSphere's report generation does not call Pillow/ImageMath, but the package finding remains unresolved.
- A temporary local PostgreSQL 18 cluster passed custom-format dump and restore; all 56 migration records and a disposable user row were verified. The temporary cluster was removed.
- Production host, TLS proxy, SMTP, managed secrets, external penetration test and production alerting are not configured.

## Employee invitation security

- Invitation tokens use 32 cryptographically random bytes; the database stores a SHA-256 digest only. The emailed link places the token in a URL fragment, so browsers do not send it in HTTP requests or referrer headers.
- Tokens expire after seven days, are invalidated on cancellation/resend, and are cleared after successful acceptance. Organization/email has a conditional unique constraint for one open invitation.
- Acceptance creates or activates the account and creates membership/profile/team assignment in one transaction; it never changes an existing account password. Public acceptance is rate-limited; create and resend are also rate-limited, and resend has a per-invite cooldown/cap.
- Managers and Team Leads can invite employees only, within managed-team scope. HR Admin cannot invite Company Admin. Invitation list and cancellation use team-scoped querysets.
- Local debug email uses Django's console backend. SMTP credentials and production sender remain environment configuration, not source values.

## Retired-data privacy

Active app code has no device/activity sampling, app usage, window titles, idle time, screenshots, keystrokes, clipboard collection, browser history or hidden employee monitoring. The `work_sessions` app shell remains only to preserve historical migrations and apply removals on upgraded databases.

## Release gates still open

- Define retention/deletion, privacy notice and incident procedures with the organization.
- Generated OpenAPI is excluded by user request; no external API key is configured or required by the app.
- Test current role boundaries with the repeatable browser journey in `verification/browser_e2e.py`.
- Resolve or risk-accept the Pillow advisory, then verify TLS, backup encryption/retention, external restore drills, dependency scanning and alerting in a selected non-production deployment environment before release review.
