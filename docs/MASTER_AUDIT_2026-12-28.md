# Innovative WorkSphere — Master Audit (2026-12-28)

## Scope and evidence

Reviewed `AI.md`, `README.md`, architecture, feature inventory, current-state, security audit/policy, role matrix, and testing/reconciliation docs before code changes. Inspected Django URL registration, the task create API/serializer/model flow, notification outbox behavior, task and role-scoped people code, and relevant tests. No `AGENTS.md` was present in the repository.

Runtime inventory: 17 Django apps (including `work_sessions`, retained for historical removal migrations), 108 registered API URL patterns, 18 workspace modules, and login, invitation acceptance, and organization setup screens. Roles implemented are Company Admin, HR Admin, Manager, Team Lead, and Employee. `docs/ROLE_PERMISSION_MATRIX.md` is the source inventory of implemented module permissions; it is not evidence that every endpoint has had an individual live browser test.

## Findings and severity

| Severity | Finding | Evidence / disposition |
|---|---|---|
| High, unresolved | Reported production task assignment HTTP 500 | Exact root cause is **not confirmed**. No production traceback/runtime log access or demo password was available, and this audit prohibits production writes. Do not treat this report as a reproduced application defect. |
| Medium, addressed in regression coverage | Assignment flows for elevated roles were not covered together by one request-level test | Added a role matrix API regression for Company Admin, HR Admin, Manager and Team Lead; all permitted assignments return 201 and persist. Employee create is 403 and leaves no record. Focused test passed. |
| Low, local setup | Six encrypted-upload tests errored on the first local full run | `DOCUMENT_ENCRYPTION_KEYS` was unset. Rerunning with the CI-only test key from `.github/workflows/ci.yml` passed the full baseline. Production encryption checks were not weakened. |
| Informational | “Channel layer is not configured” warning | Expected by `test_failed_dispatch_is_retried_with_backoff`, which intentionally mocks an absent channel layer and checks retry state. Focused outbox suite passed 6/6. |
| Informational | GitHub Actions run #26 was cancelled | Workflow has `cancel-in-progress: true`; run #26 was superseded by the next push. The later run #27 completed successfully. No workflow change was warranted for a deliberately superseded run. |

No other reproducible critical/high application defect was established by this source-and-test audit. This is not a claim that every production bug has been found.

## Task assignment trace

`POST /api/v1/organizations/{organization_id}/tasks/` is role-gated in `TaskListCreateView`. `TaskSerializer` scopes active assignees to the organization, and Manager/Team Lead assignees to managed teams; project/template and assignee team consistency are validated. Serializer creation is atomic and records the task, initial `ASSIGNED` transition, and audit event. The view's atomic `perform_create` then creates the recipient notification/outbox intent and evaluates task-assigned automation. The existing request/response contract accepts `project_id: null` and an ISO deadline.

The new test exercises a valid no-project future-deadline assignment for each of Company Admin, HR Admin, Manager, and Team Lead. It verifies HTTP 201, persisted task, initial transition, notification record, employee list visibility, and employee denial. This proves the current local code path for fixture data; it does **not** identify the live 500's root cause or certify production configuration/data.

## Role and module access summary

The detailed source-derived matrix remains in [`ROLE_PERMISSION_MATRIX.md`](ROLE_PERMISSION_MATRIX.md). Verified task policy in source/tests:

| Role | Task list scope | Create/assign | Work transitions | Review |
|---|---|---:|---|---|
| Company Admin | Organization | Yes | Only as assigned employee | Organization tasks, no self-approval |
| HR Admin | Organization | Yes | Only as assigned employee | Organization tasks, no self-approval |
| Manager | Managed teams | Yes | Only as assigned employee | Authorized managed-team tasks |
| Team Lead | Assigned/managed teams | Yes | Only as assigned employee | Authorized managed-team tasks |
| Employee | Own assigned tasks | No | Own assigned task, per transition rules | Cannot approve |

Other modules were inventory/source-reviewed through their registered routes and the existing permission matrix, but this pass did not create separate test users and browser-test every operation in all 108 route patterns. Cross-tenant checks remain enforced in scoped querysets/mixins as documented; exhaustive endpoint-by-endpoint mutation testing remains open.

## Verification

| Check | Result |
|---|---|
| `python manage.py test` with the CI test-only encryption-key environment | 232 passed, 4 skipped; `System check identified no issues` |
| `notifications.test_outbox` | 6 passed; expected retry warning logged |
| `python manage.py check` | Passed |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `npm test` | 93 passed across 3 files |
| `npm run build` | Passed |
| Browser E2E across all five roles / production task failure reproduction | Not run / blocked by lack of authorized production traceback and credentials |
| Local Docker/PostgreSQL/Redis integration | Not run in this audit; service-dependent tests account for skips |

## Changed files and data safety

- `backend/tasks/tests.py`: added one role-aware task assignment regression test. No app runtime code changed.
- `AI.md`: appended current audit evidence, test setup requirement, and unresolved production blocker.
- `docs/MASTER_AUDIT_2026-12-28.md`: this audit record.
- No migration was created. No database was reset or modified outside disposable test databases. No production records or settings were touched.
- No Git commit or push was made. No deployment was started.

## Manual follow-up checklist for a separately authorized staging run

1. Use an isolated staging organization with a Company Admin, HR Admin, Manager, Team Lead, and active Employee assigned to the lead's team.
2. Record a request correlation ID and backend traceback/logs for any failing task submission; do not use a real employee's private data in the report.
3. As each management role, create a task with `project_id: null`, a future ISO deadline, and a valid in-scope employee. Confirm HTTP 201, refresh, and confirm task/history/notification persistence.
4. As Employee, confirm the task appears and direct task creation returns 403 without creating a record.
5. Repeat with an out-of-scope team and another organization; confirm denial without leaking whether the other tenant's employee exists.
6. Exercise accept → start → submit → manager/team-lead review, including requested changes and resubmission; confirm no self-approval.
7. Verify the notification outbox worker and authenticated WebSocket using staging Redis, then confirm retries do not duplicate the task.
8. Inspect staging logs for any 500 and correlate it to the request before proposing a code change. Do not apply migrations or change production settings during this checklist.

## Remaining limitations

- The reported live HTTP 500 remains unresolved until an authorized traceback or a staging reproduction is supplied.
- This audit did not exhaustively browser-test every role/module/action combination, perform production load/security testing, or validate the hosted app's runtime dependencies.
- Full application security, accessibility, and production readiness cannot be certified from the checks above.
