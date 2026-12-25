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
- Team manager, team lead and department links resolve to records from the same organization; serializer querysets enforce that boundary. Team leads are stored separately from team managers so both roles can manage the same team.

The custom User includes `is_email_verified`. New self-registration accounts remain inactive until their time-limited email token is accepted. Existing verified-account membership and manager employee-add flows remain supported alongside invitations.

`organizations.0002_organizationinvitation` stores organization-scoped invitations, role/team/designation, token digest, expiry, resend state, and accepted/cancelled timestamps. A conditional unique constraint permits only one open invitation per organization/email. Raw invitation tokens are never stored.

## Implemented task entities

- `tasks.0001_initial` defines tenant-owned Task, TaskSubmission, and TaskTransition rows. `tasks.0002_task_project` adds the optional project relation; `tasks.0003_taskdependency` adds task prerequisite links; `tasks.0004_taskchecklistitem` adds ordered checklist items; `tasks.0005_tasktemplate_task_template_tasktemplatechecklistitem_and_more` adds team-scoped task templates and optional source-template relation; `tasks.0006_tasktransition_task_rev_status_time_idx` adds an evidence-backed `(task, to_status, created_at DESC)` index for latest-submission review lookups.
- Task references an organization, assigned Employee, creator, and optionally a Project and source TaskTemplate; priority, status, schedule, estimate, and approval requirement are persisted.
- A linked project must be owned by a team the assigned employee belongs to. The nullable `SET_NULL` relation preserves a task if its project is removed.
- A dependency joins two tasks in the same project; task start checks that all prerequisites have `APPROVED` status.
- A checklist item belongs to a task, tracks completion and display order, and must be complete before evidence submission.
- A TaskTemplate belongs to one Team, stores reusable task defaults and ordered checklist definitions. Creating from a template copies values into the task and creates independent checklist rows; deleting a template sets the source relation null and does not alter assigned work.
- Each submission stores evidence separately so rejected work can be resubmitted without losing prior evidence.
- TaskTransition records actor, from/to status, comment, optional submission, and timestamp. Model saves/deletes reject edits to existing transition rows.
- Transitions run inside `transaction.atomic()` with `select_for_update()` on the task row.

## Phase 11 project foundation

- `projects.0001_initial` creates `Project`, owned by exactly one existing `Team`; organization scope derives from the team's organization.
- A project stores name, description, status, optional start/due dates, creator, and timestamps. Team/name is unique; team/status is indexed.
- Tasks can optionally reference a project; the task API validates organization, manager scope, and assignee team membership.
- Project progress is calculated from linked task statuses at read time; no progress column or migration is needed.
- `projects.0002_projectmilestone` adds project-owned milestone checkpoints with status, optional due date, creator and audit events.
- Task dependency state is calculated from linked task statuses and is not stored separately.

## Retired desktop schema
- The `work_sessions` migration history is retained so upgrades can remove its old tables safely.
- `work_sessions.0003_remove_activityevent_activity_org_emp_time_idx_and_more` drops the retired activity-event table.
- `work_sessions.0004_remove_device_device_org_employee_idx_and_more` drops the retired Device and WorkSession tables.
- Desktop activity tracking remains retired. Browser attendance is implemented separately in the `attendance` app and has no device/activity fields.
- `notifications.0001_initial` implements tenant-owned, recipient-scoped notifications with idempotent event keys, read timestamps, and an inbox index.
- `notifications.0002_alter_notification_kind` adds the task-progress notification kind; no table or column was added.
- Real-time delivery adds no persisted fields: notification events are sent to Redis Channels groups after their database transaction commits.

## Business audit events

- `audit.0001_initial` creates tenant-owned `AuditEvent` rows with actor, action, target type/ID, correlation UUID, minimal JSON metadata, and creation time.
- `audit.0002_auditretentionpolicy` adds one optional organization-owned retention period, configured by Company Admin/HR Admin. No policy means events are retained. The daily command reports eligible rows first by default and deletes only when explicitly run with `--execute`; the Compose retention worker supplies that flag after an organization configures a period.
- `audit.0003_audit_event_database_guard` installs a PostgreSQL trigger that rejects raw event updates and deletes. The retention command sets a transaction-local guard only while deleting eligible events. SQLite keeps the application-level guard.
- Organization deletion is protected while audit events exist. Existing audit rows reject instance updates/deletes and queryset bulk updates/deletes through the application model API.
- Current business transactions record organization/membership, department/team, employee/status, task/project, attendance/leave/timesheet/shift, collaboration, assets, private-document access, and automation events. Audit reads and retention settings are Company Admin/HR Admin only and organization scoped.

## Workflow automation

- `automation.0001_initial` creates organization-owned `AutomationRule` and `AutomationExecution` records. Rules can optionally belong to a team, define a supported task event/deadline trigger, notification recipient, message, enabled/archive state and record their creator. `automation.0004_automationrule_lead_time_hours_and_more` adds configurable deadline lead time and overdue repeat interval in elapsed hours (1–720); `automation.0005_alter_automationrule_trigger` adds the task-started trigger choice without changing table shape.
- Rule names are unique per organization. Executions store the task, source transition key, outcome, recipient count, attempts and failure text; `(rule, source_event_key)` is unique for idempotency.
- Rule/trigger and execution/status indexes support tenant-scoped management lists. Archiving disables and hides a rule while preserving execution history; retention policy remains to be defined. The scheduler derives an idempotency key from rule, task, deadline and reminder window, so repeated polling does not create duplicate notifications.
- Metadata excludes task evidence/comments, credentials and passwords. The audit app provides tenant-scoped event export and PostgreSQL database-level immutability controls.

## Manual attendance

- `attendance.0001_initial` creates `AttendanceRecord` with tenant, employee, start/end timestamps and audit-compatible IDs.
- A conditional unique constraint permits one open record per employee; a check constraint prevents an end time before the start time. Organization/start-time is indexed for scoped history.
- Clock times come from the server on explicit browser actions. There are no shift, break, overtime, correction or leave fields in this initial slice.
- `attendance.0005_shiftpattern_shiftassignment_and_more` adds organization-owned patterns (local start/end, overnight, break minutes, weekdays and active state) and effective-dated employee assignments. Database constraints keep pattern names unique per organization and validate date ordering; serializer validation prevents overlapping employee assignments.
- Monthly attendance reconciliation compares manual intervals with the effective shift pattern for each organization-local date and excludes configured holidays. It reports attended/missed scheduled days, shortfall and above-shift duration as information only; it does not calculate payroll or legal overtime.
- `attendance.0006_organizationholiday_leavetype_accrual_days_per_month_and_more` adds organization holiday dates and per-leave-type working weekdays plus optional monthly accrual. Balance and request-day calculations exclude configured holidays/non-working weekdays; monthly credits use completed anniversaries from the later of employee joining date and leave-year start, capped by the explicit annual allowance. A null accrual rate preserves the configured full-year allowance behavior.

Employee lifecycle templates are organization scoped and copy step titles into each checklist; later template edits do not change existing employee checklists. Completing a required offboarding checklist gates organization-specific access deactivation. The `people_employee.offboarded_at` timestamp records the HR action without deleting the employee or work history.

## Helpdesk

- `helpdesk.0001_initial` creates `SupportTicket` and `TicketMessage`. Tickets belong to an organization and requester Employee; messages belong to a ticket and author User.
- `helpdesk.0004_ticketattachment_and_more` adds encrypted private ticket attachments, organization-configured attachment retention, a per-ticket creation index and a 1–3650 day retention constraint.
- Audit metadata records ticket/message IDs and status only. Ticket text remains in the tenant-scoped ticket tables and is not copied into the audit stream.
- `helpdesk.0002_supportticket_first_responded_at_and_more` adds optional organization response/resolution hour targets and ticket due/actual timestamps. Targets are elapsed hours and affect tickets created after the policy is configured. The SLA worker sends idempotent overdue notifications and prunes attachments when a retention period is configured.

## Team calendar

- `team_calendar.0001_initial` creates team-owned `TeamCalendarEvent` rows with title, description, start/end timestamps and creator.
- A database check requires `ends_at > starts_at`; team/start is indexed for event list queries. Team relation defines tenant and read visibility.
- `team_calendar.0002` adds bounded weekly recurrence. `team_calendar.0003_calendarfeedtoken` stores a hash of each user's revocable ICS subscription token; events remain scoped by that user's current membership and team visibility.

## Performance reviews and goals

- `performance.0001_initial` creates organization-scoped employee reviews and goals.
- Reviews store period, optional 1–5 rating, summary/strengths/development text, reviewer and DRAFT/SHARED/ACKNOWLEDGED timestamps. One review is allowed per employee and exact date period; period and rating constraints are enforced in the database.
- Goals store title, description, employee, start/due dates, 0–100 progress and ACTIVE/COMPLETED/CANCELLED status. Date and progress constraints are enforced in the database. Review/goal narrative text is not copied to audit metadata.

## Announcements

- `announcements.0001_initial` creates organization-owned `Announcement` rows with title, text body, creator and creation time.
- Organization/creation-time is indexed for the member feed. Publication audit events include target identity only and do not duplicate the message body.
- The current slice has no scheduling, edits, deletion, read receipts or attachment storage.

## Assets

- `assets.0001_initial` creates organization-owned `Asset` rows linked to a team and optionally an assigned employee.
- Asset codes are unique within each organization; organization/status is indexed. The status is derived as `AVAILABLE` or `ASSIGNED` from assignment in this slice.
- Audit events store target/team/assignee IDs only. Serial number is kept in the asset table and is excluded from audit metadata.

## Private employee documents

- `employee_documents.0001_initial` stores organization, employee, title/category, private file path, original display filename, byte size, uploader and creation time.
- The file path uses a generated UUID under `PRIVATE_DOCUMENT_ROOT`; it is not exposed as a URL. Authorized downloads go through the API.
- Metadata is indexed by organization/employee/creation time. Audit metadata excludes document title, original filename and PDF bytes.
- Automatic retention is not configured; employee or Company/HR Admin deletion is available while the record policy remains to be defined.

## Index and isolation plan

Add composite indexes beginning with organization and common filter fields (for example `(organization, status)` or `(organization, created_at)`). Enforce tenant visibility in application querysets and permission tests. PostgreSQL row-level security may be added as defense in depth after connection pooling and role behavior are designed; it is not yet enabled.

## Migration state

Migrations exist for accounts, organizations, people, projects, tasks, attendance, helpdesk, team_calendar, announcements, assets, employee_documents, automation, the retired work_sessions schema, notifications and audit. The full local backend suite applies them to its isolated test database and migration drift checks pass. No production database is connected.
