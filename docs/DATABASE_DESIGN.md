# Database design

## Conventions

- UUID primary keys for business records.
- UTC, timezone-aware timestamps.
- Tenant-owned rows carry an organization foreign key directly where practical.
- Database unique constraints backstop serializer/service validation.
- Migrations are the only schema-change mechanism.
- Audit and task transition records are append-only once those modules are implemented.

## Phase 1 entities

### User

Custom Django user. Email is the unique login identifier. A user may have memberships in multiple organizations; organization role is not a global user field.

### Organization

`id`, `name`, `slug`, `status`, `timezone`, `created_at`, `updated_at`. Slug is unique; status initially supports active and suspended.

### OrganizationMembership

`id`, `organization_id`, `user_id`, `role`, `status`, `created_at`, `updated_at`. Unique `(organization_id, user_id)`. Role choices start with `COMPANY_ADMIN`, `HR_ADMIN`, `MANAGER`, `TEAM_LEAD`, and `EMPLOYEE`. Pending invitation workflow is a later milestone.

## Implemented people entities

- `people.0001_initial` implements Department and Team with organization-scoped uniqueness. TeamMembership connects employees and teams with unique `(team, employee)`.
- Employee profile references Organization and User; employee code is unique per organization, and a user can have at most one employee profile in an organization.
- Team manager and department links resolve to records from the same organization; serializer querysets enforce that boundary.

The custom User includes `is_email_verified`. New self-registration accounts remain inactive until their time-limited email token is accepted. OrganizationInvitation is not used; an admin can add an already verified account by email.

## Implemented task entities

- `tasks.0001_initial` defines tenant-owned Task, TaskSubmission, and TaskTransition rows.
- Task references an organization, assigned Employee, and creator; priority, status, schedule, estimate, and approval requirement are persisted.
- Each submission stores evidence separately so rejected work can be resubmitted without losing prior evidence.
- TaskTransition records actor, from/to status, comment, optional submission, and timestamp. Model saves/deletes reject edits to existing transition rows.
- Transitions run inside `transaction.atomic()` with `select_for_update()` on the task row.

## Implemented desktop entities
- `work_sessions.0001_initial` implements tenant-owned Device and WorkSession records. Device installation IDs are unique per organization; active sessions are unique per organization and employee. Indexes support employee device listing and active-session reads.
- `work_sessions.0002_activityevent` implements ActivityEvent with organization, employee, device, and originating work session references. `(device, client_event_id)` is unique for idempotent retries; an organization/employee/time index supports scoped summaries. Records hold executable/bundle IDs and durations, not window titles.
- Attendance and audit rows remain planned.
- `notifications.0001_initial` implements tenant-owned, recipient-scoped notifications with idempotent event keys, read timestamps, and an inbox index.
- `notifications.0002_alter_notification_kind` adds the task-progress notification kind; no table or column was added.
- Real-time delivery adds no persisted fields: notification events are sent to Redis Channels groups after their database transaction commits.

## Index and isolation plan

Add composite indexes beginning with organization and common filter fields (for example `(organization, status)` or `(organization, created_at)`). Enforce tenant visibility in application querysets and permission tests. PostgreSQL row-level security may be added as defense in depth after connection pooling and role behavior are designed; it is not yet enabled.

## Migration state

Migrations exist for accounts, organizations, people, tasks, work_sessions, and notifications. The full local backend suite applies them to its isolated test database and migration drift checks pass. GitHub-hosted CI has not run; no production database is connected.
