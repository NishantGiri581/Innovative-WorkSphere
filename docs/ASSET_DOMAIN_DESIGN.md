# Team asset inventory — Phase 13 slice

Each asset belongs to one organization team and receives an organization-unique asset code. Managers/team leads can register and assign assets only within teams they manage. Company Admin/HR Admin have organization-wide scope. Employees can read only assets assigned to them. Assignment is limited to active employees who belong to the asset's team.

This first slice has available/assigned state derived from whether an employee is assigned. It supports registration and reassignment, but not asset returns history, maintenance lifecycle, procurement, depreciation, attachments or deletion. Serial numbers stay in the asset record and are excluded from audit metadata.
