# Organization announcements — Phase 13 slice

Management roles publish a plain text title/body to the active organization. Every active organization member can read the feed. The API derives tenant and author from the authenticated membership and does not accept a client-supplied organization or author.

Publication is immediate. The current slice has no attachments, scheduling, editing, deletion, audience targeting, read receipts or external delivery. Audit metadata records the event and target ID without copying message text.

Manager/team-lead publication is organization-wide in this first slice. If team-only announcements are needed, add an explicit audience/team field and scope tests before exposing it.
