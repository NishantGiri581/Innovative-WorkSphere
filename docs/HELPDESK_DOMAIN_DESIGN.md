# Helpdesk domain — Phase 13

## Scope

The helpdesk stores organization-owned tickets, text replies and private PDF/JPEG/PNG attachments. Optional elapsed-hour response/resolution targets timestamp first response and resolution, and a worker creates idempotent in-app escalations. Optional attachment retention is organization-configured; blank disables automatic pruning.

## Access rules

- Employees create tickets for their own active employee profile and can read/reply only to their own tickets.
- Managers and Team Leads can read/reply/update status for tickets requested by employees in teams they manage. They can also use their own employee profile to create a ticket.
- Company Admin and HR Admin can read/reply/update status across their active organization and can create a ticket for their own profile.
- Every route requires active organization membership; ticket IDs from another tenant or outside team scope return not found.
- Attachment upload and download use the same requester/team/admin scope. Files are capped at 10 MiB, signature-checked, stored in private encrypted storage and served with `nosniff` and `no-store` headers.

## Workflow and privacy

- Ticket states are Open, In progress, and Resolved. Management roles update status; requester identity and description are immutable after creation in this slice.
- Replies are append-only through the API and visible to the same ticket audience. Audit metadata records action and identifiers but never ticket/reply text or file content.
- The Compose SLA worker sends overdue reminders and runs bounded attachment pruning. Retention is disabled until a Company Admin or HR Admin configures a duration from 1 to 3650 days.
- External email delivery and user-managed attachment deletion are outside this phase scope; the worker is the automatic deletion path.
