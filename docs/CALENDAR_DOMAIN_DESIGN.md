# Team calendar domain — Phase 13

## Scope

The calendar stores shared team events with title, optional description, start/end timestamps and creator. Events may repeat weekly for at most one year. Users can create a private, revocable ICS subscription for read-only synchronization with external calendar clients.

## Access rules

- Employees can read events for teams where they have membership.
- Managers and Team Leads can read and manage events for teams they manage.
- Company Admin and HR Admin can read and manage events across the organization.
- Events outside the active tenant/team scope are hidden by the backend queryset.
- Feed tokens are 32-byte random values returned once to the user; only SHA-256 digests are stored. The feed re-evaluates the owner's current membership/team scope and can be revoked immediately.

## Boundaries

Event end must be after its start. ICS feeds provide read-only sync; provider write-back, email invite delivery, reminders, availability and private personal events remain outside this scope. Changes are audited with event/team IDs only.
