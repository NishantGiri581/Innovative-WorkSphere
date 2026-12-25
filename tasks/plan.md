# Innovative WorkSphere Phase Completion Plan

## Overview

Complete the locally implementable gaps recorded for Phases 4, 7–10, and 12–16, preserve existing user work, and report infrastructure-dependent launch gates accurately. The user authorized continuation across these phases.

## Architecture decisions

- Keep each organization-specific HR, retention, automation, and review policy configurable; do not impose legal or payroll defaults.
- Keep tenant/role checks in backend querysets and services; record audit metadata without private text, evidence, credentials, or file names.
- Keep production deployment and external synchronization gated on an actual host, managed secrets, and external credentials.

## Ordered work

1. **PostgreSQL compatibility and baseline** — Fix the five invitation-flow PostgreSQL failures; run focused invitation tests and task tests on disposable PostgreSQL. Acceptance: both focused suites pass and no local SQLite data is used.
2. **Phases 4, 7, 10, 16 local verification** — Expand and run local role-based Playwright/accessibility checks for all shipped screens, and verify Redis-backed notifications when local Redis is available. Acceptance: local reports are repeatable and results documented.
3. **Phase 9 audit operations** — Add an organization-configurable retention control with no deletion until a policy is explicitly configured; inspect representative PostgreSQL query plans and add indexes only with evidence. Acceptance: tenant-scoped controls, safe retention behavior, and regression coverage.
4. **Phase 12 HR workflows** — Add configurable leave accrual/holiday/weekend rules, shift-to-attendance reconciliation/overtime, and guided onboarding/offboarding checklists. Acceptance: explicit per-organization settings, scoped workflows, audit coverage, API/UI, and tests.
5. **Phase 13 collaboration operations** — Add configurable helpdesk SLA and calendar recurrence; define private document retention/encryption behavior with safe defaults and deployment-key handling. Acceptance: APIs/UI, tenant boundaries, audit events, and tests; external calendar sync remains credential-dependent.
6. **Phase 14 reviews and goals** — Build organization-configurable review cycles and employee goals with scoped manager/HR access. Acceptance: complete review lifecycle, audit history, UI, and tests.
7. **Phase 15 automation coverage** — Add selected existing-domain triggers and safe actions (in-app notifications/report links/calendar notices), configuration and tests; keep AI disabled unless a local model/runtime is present. Acceptance: idempotent scoped executions and no user-supplied code execution.
8. **Phase 8/16 release gates** — Re-run CI-equivalent checks and document host-dependent verification. Acceptance for 100% production readiness requires an actual target host/domain, managed secrets, deployment access, and external service credentials.

## Risks and boundaries

- HR accrual, holiday, overtime, review, and retention rules are business policy. Implement organization-configurable rules and require explicit configuration before any consequential calculation or deletion.
- App encryption cannot protect files if deployment key management and backup encryption are absent.
- Hosted CI, real production telemetry, external calendar sync, and production browser checks require services/credentials not present in this workspace.
