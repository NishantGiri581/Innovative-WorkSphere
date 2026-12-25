# Project domain — Phase 11 foundation

## Bounded slice

Phase 11 adds team-owned projects with list, create, and update operations. A project groups a team's work and does not replace tasks. Milestones, task-to-project linking, dependencies, checklists, and reusable task templates are implemented.

## Terms and invariants

- **Project:** a named work container owned by exactly one existing organization team. Its organization is derived from that team. Organization-wide projects without a team are excluded so project visibility always has a clear team boundary.
- **Project status:** Planned, Active, On hold, Completed, or Cancelled.
- **Date range:** optional start and due dates; when both exist, due date must be on or after the start date.
- **Name:** unique within a team, case-insensitively.
- **Membership:** Company Admin and HR Admin can manage projects in any team in their organization. Managers and Team Leads can manage projects only for teams they manage. Employees can read projects for teams where they are members and cannot create or update them.
- **Tenant isolation:** project list/detail operations are scoped to an active organization membership; foreign-organization and unmanaged-team projects are not disclosed.

## Task-to-project association

- A task may have no project or one project.
- When linked, the project must be in the task’s organization, within the manager’s project visibility, and owned by a team the assigned employee belongs to.
- Removing a project clears the optional link while preserving the task.
- The task create API and browser assignment form can set this link. Task responses expose the project name for tracking.

## Project progress rollup

- Project API responses expose linked task count, approved task count, cancelled task count, and a completion percentage.
- Only `APPROVED` tasks count as complete. `CANCELLED` tasks are reported separately and excluded from the percentage denominator.
- Formula: rounded percentage = approved tasks ÷ (all linked tasks − cancelled tasks) × 100. A project with no non-cancelled tasks reports 0%.
- Counts are calculated per visible project in the database query; no stored or manually maintained progress field is added.

## Project milestones

- A milestone belongs to exactly one project and has title, optional description, status, and optional due date.
- Status values are Planned, In progress, Completed, and Cancelled.
- If the project has start/due dates, a milestone due date must fall inside that range.
- Project-visible members can read milestones. Project managers (Company Admin, HR Admin, Manager, Team Lead) can create milestones and update their status within existing project scope.
- Creation and updates record project-scoped audit events.

## Task dependencies

- A task may depend only on other tasks in the same project. Task A depends on B means B must be approved before A can start.
- Self-links and cycles are rejected; cancelled tasks cannot be added as prerequisites.
- Managers can add or remove dependencies while the dependent task remains assigned. Employees may accept a blocked task, but cannot start it until every prerequisite is approved.
- Dependency changes record audit events and follow existing task tenant/team scope.

## Task checklists

- Managers add ordered checklist items before the task is accepted. Managers can remove them in that same assignment window.
- The assigned employee can check/uncheck items after accepting the task and while working or resubmitting after changes.
- A task with checklist items cannot be submitted for review until every item is complete. A task without checklist items follows the existing workflow.
- Checklist definition, progress and removal are tenant/task scoped and audit logged.

## Task templates

- A template belongs to one team and stores a manager-selected name, task title, description, priority, estimate, approval setting and ordered checklist titles.
- Managers and Team Leads can manage templates only for their managed teams. Company Admin and HR Admin can manage templates across the organization. Employees cannot read template management routes.
- A manager can edit or remove a template and apply it while assigning a task to an employee on the same team.
- Applying a template copies its defaults and checklist items into the task. Later template edits/deletion do not change already assigned tasks.
- Template creation, update and removal are tenant-scoped and audit logged.

## Manual attendance

- An attendance record is an interval with a server-set start and optional server-set end. Employees can have multiple completed intervals and at most one open interval.
- Any active organization member with an active employee profile can clock themselves in/out from the browser. Managers/team leads list their own and managed-team records; Company Admin/HR Admin list organization records.
- Starting twice or ending without an open interval returns HTTP 409. Corrections and manager overrides are not part of this slice.
- No device, application, location, screenshot, keyboard or browser activity is collected. Shift, break, overtime and leave policy remain open.

## Helpdesk tickets

- A ticket is tenant-owned, requested by one active employee profile, and stores subject, description, status and text-only replies.
- Employees can read/reply only to their tickets. Managers/team leads can read/reply/update status for employees in managed teams; Company Admin/HR Admin have organization scope.
- Ticket status updates and replies produce audit events with IDs/state only. Ticket content is not copied into audit metadata.
- Attachments, deletion/retention policy, SLAs, escalation and external notification delivery are excluded from this slice.

## Team calendar

- An event belongs to one team and stores a title, optional description, start/end times and creator.
- Employees read events for their member teams. Managers/team leads manage events for managed teams; Company Admin/HR Admin manage events organization-wide.
- Event end must be later than start. Event changes are audit logged with identifiers only; external providers and invitee lists are not stored.

## Organization announcements

- An announcement belongs to one organization and stores a title, text body, creator and publish time.
- Every active member reads organization-wide updates; management roles publish. Audit metadata does not duplicate the text.
- Scheduling, edit/delete, audience targeting, read receipts and attachments are not included.

## Team assets

- An asset belongs to an organization and team, has an organization-unique asset code, and may be assigned to one active member of that team.
- Managers/team leads manage managed-team assets; Company Admin/HR Admin have organization scope; employees read only assets assigned to them.
- Status is derived as available/assigned in this slice. Maintenance lifecycle, return history, depreciation and deletion are not included.

## Private employee documents

- Employee PDFs belong to one active employee profile and organization. The employee can access their own files; Company Admin/HR Admin have organization scope; managers/team leads are denied.
- Files have a 10 MiB limit, random server-side storage keys and authenticated attachment downloads. Audit metadata stores IDs only.
- Employee and admin/HR deletion is implemented. Automatic retention and legal holds are undefined; encrypted storage and backups must be supplied by deployment infrastructure.

## Later work

No external provider or API key is involved. Private documents, HR performance evaluation and automation rules remain future work.
