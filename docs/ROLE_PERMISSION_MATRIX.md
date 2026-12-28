# Current Role Permission Matrix

**Scope:** permissions present in the current code as of 2026-12-28. Managers have organization-wide employee-management and work visibility. Passwords are write-only credentials: a manager can set or reset one but cannot read an existing password.

| Capability | Company Admin | HR Admin | Manager | Team Lead | Employee |
|---|---:|---:|---:|---:|---:|
| Create/list/retrieve own organizations through membership | Yes | Yes | Yes | Yes | Yes |
| Add/update organization memberships | Yes | Yes | No | No | No |
| Send/cancel/resend invitations | All organization roles | HR Admin, Team Lead, Employee; not Company Admin or Manager | HR Admin, Team Lead, Employee; HR Admin receives organization-wide access | Employees on assigned teams | No |
| Manage department records | Yes | Yes | No | No | No |
| Create/update teams and team membership | Yes | Yes | No | No | No |
| Read organization employee directory | Yes | Yes | Organization-wide | Managed teams | Own profile only |
| Create a profile for an already active organization member with chosen code | Yes | Yes | No | No | No |
| Create employee account, set initial password, and add generated code/team | No; separate manual-code profile flow | No; separate manual-code profile flow | Yes | No | No |
| Reset employee password | Yes | Yes | Any employee in the organization; sessions revoked | No | No |
| Assign tasks | Organization-wide | Organization-wide | Organization-wide | Managed teams | No |
| Accept/start/submit assigned task | No, unless also assignee role | No, unless also assignee role | No, unless also assignee role | No, unless also assignee role | Own assigned tasks |
| Approve/reject submitted tasks | Yes | Yes | Organization-wide | Authorized managed team tasks | No; self-approval is blocked |
| Read analytics | Active organization employees/tasks | Active organization employees/tasks | Organization-wide | Managed teams | Own scope |
| Clock in/out for self and read attendance | Own active employee profile and organization records | Own active employee profile and organization records | Own active profile plus organization records | Own active profile plus managed-team records | Own active profile and records |
| Request/cancel attendance correction; review corrections | Own request; organization review | Own request; organization review | Own request; organization-wide review | Own request; managed-team review | Own records/requests only |
| Read monthly attendance summary | Organization | Organization | Organization | Managed teams | Own only |
| Configure shift patterns | Yes | Yes | No | No | No |
| Assign/read shifts | Organization | Organization | Organization and self | Managed teams and self | Own assignments only |
| Create/read/submit/correct timesheets | Own profile; organization read/review | Own profile; organization read/review | Own plus organization; review organization submissions | Own plus managed-team; review managed-team submissions | Own profile and sheets only |
| Configure leave types | Yes | Yes | No | No | No |
| Request/cancel leave; read balances | Own and organization scope | Own and organization scope | Own plus organization scope | Own plus managed-team scope | Own only |
| Approve/reject leave | Organization requests; no self-review | Organization requests; no self-review | Organization requests; no self-review | Managed-team requests; no self-review | No |
| Create/read/reply to helpdesk ticket | Own profile and organization tickets | Own profile and organization tickets | Own profile plus organization tickets | Own profile plus managed-team tickets | Own tickets only |
| Change helpdesk ticket status | Organization | Organization | Organization tickets | Managed-team tickets | No |
| Read/mark notification | Own organization inbox | Own organization inbox | Own organization inbox | Own organization inbox | Own organization inbox |
| Read organization audit events | Yes | Yes | No | No | No |
| Read organization announcements | Active organization | Active organization | Active organization | Active organization | Active organization |
| Publish organization announcements | Yes | Yes | Yes | Yes | No |
| Read assets | Organization | Organization | Organization | Managed teams | Assigned to self |
| Register or reassign assets | Organization | Organization | Organization | Managed teams | No |
| Read employee documents | Organization | Organization | Organization | No | Own documents |
| Upload/delete employee documents | Organization | Organization | Organization | No | Own documents |
| Read/create performance goals | Organization | Organization | Organization and own | Managed teams and own | Own only |
| Update goal progress | Organization | Organization | Organization and own | Managed teams and own | Own only |
| Create/share performance reviews | Organization | Organization | Organization | Managed teams | No |
| Read/acknowledge shared reviews | Organization | Organization | Organization and own shared reviews | Managed teams and own shared reviews | Own shared reviews only |
| Upload/download helpdesk attachments | Organization tickets | Organization tickets | Organization tickets | Managed-team and own tickets | Own tickets only |
| Create/revoke personal calendar feed | Own event visibility | Own event visibility | Own event visibility | Own event visibility | Own event visibility |
| Read projects | Organization | Organization | Organization | Managed teams | Member teams |
| Create/update projects | Any organization team | Any organization team | Any organization team | Managed teams | No |
| Platform-wide administration | Not implemented | Not implemented | Not implemented | Not implemented | Not implemented |
| Auditor / department-head-specific permission set | Not implemented | Not implemented | Not implemented | Not implemented | Not implemented |

## Enforcement evidence

- `organizations.views.OrganizationMembershipScopeMixin` limits membership mutations to Company Admin and HR Admin.
- `people.permissions.OrganizationScopedMixin` limits general people writes to Company Admin and HR Admin, with Manager-only employee account creation and password reset exceptions. Manager employee and work data is organization-wide; Team Lead access stays team-scoped.
- Task views and transition services enforce manager/team scope, assigned-employee actions and no self-approval.
- WebSocket subscriptions require an active organization membership and are restricted to the user's notification group.
- Cross-tenant, employee-self-scope, manager/team scope, task transition and notification recipient tests execute in the backend suite.

## Known limits

- Roles are fixed `OrganizationMembership.Role` choices, not an extensible permission table.
- There is no platform super-admin, auditor or department head role.
- Team Leads use an explicit team assignment separate from the team manager and receive scope for that assigned team.
- Performance review narratives are private to organization HR/Admin, managed-team management and the reviewed employee after a review is shared. Review text is excluded from audit metadata.
