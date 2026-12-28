import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App.jsx'
import { InvitationAcceptView } from './components.jsx'
import * as api from './api.js'

vi.mock('./api.js', () => ({
  auditEventExportUrl: organizationId => `/api/v1/organizations/${organizationId}/audit-events/export/`,
  timesheetExportUrl: organizationId => `/api/v1/organizations/${organizationId}/timesheets/export.csv`,
  analyticsReportExportUrl: (organizationId, periodDays = 30, filters = {}, format = 'csv') => {
    const params = new URLSearchParams()
    if (filters.start_date && filters.end_date) {
      params.set('start_date', filters.start_date)
      params.set('end_date', filters.end_date)
    } else params.set('period_days', String(periodDays))
    for (const key of ['department_id', 'team_id', 'employee_id', 'project_id', 'task_status']) if (filters[key]) params.set(key, filters[key])
    return `/api/v1/organizations/${organizationId}/analytics/summary/export.${['xlsx', 'pdf'].includes(format) ? format : 'csv'}?${params.toString()}`
  },
  login: vi.fn(), listOrganizations: vi.fn(), createOrganization: vi.fn(), createMembership: vi.fn(), createInvitation: vi.fn(), cancelInvitation: vi.fn(), resendInvitation: vi.fn(), acceptInvitation: vi.fn(), createProject: vi.fn(), createProjectMilestone: vi.fn(), updateProjectMilestone: vi.fn(), createTaskTemplate: vi.fn(), updateTaskTemplate: vi.fn(), removeTaskTemplate: vi.fn(), createEmployeeLifecycleChecklistTemplate: vi.fn(), offboardEmployee: vi.fn(), listCalendarEvents: vi.fn(), createCalendarEvent: vi.fn(), listAnnouncements: vi.fn(), createAnnouncement: vi.fn(), listAssets: vi.fn(), createAsset: vi.fn(), listEmployeeDocuments: vi.fn(), uploadEmployeeDocument: vi.fn(), downloadEmployeeDocument: vi.fn(), deleteEmployeeDocument: vi.fn(), listAttendance: vi.fn(), listAttendanceCorrections: vi.fn(), createAttendanceCorrection: vi.fn(), transitionAttendanceCorrection: vi.fn(), listAttendanceMonthlySummary: vi.fn(), listShiftPatterns: vi.fn(), listShiftAssignments: vi.fn(), createShiftPattern: vi.fn(), createShiftAssignment: vi.fn(), listTimesheets: vi.fn(), createTimesheet: vi.fn(), updateTimesheet: vi.fn(), transitionTimesheet: vi.fn(), listLeaveTypes: vi.fn(), listLeaveRequests: vi.fn(), listLeaveBalances: vi.fn(), createLeaveType: vi.fn(), createLeaveRequest: vi.fn(), transitionLeaveRequest: vi.fn(), clockIn: vi.fn(), clockOut: vi.fn(), listHelpdeskTickets: vi.fn(), createHelpdeskTicket: vi.fn(), updateHelpdeskTicket: vi.fn(), updateHelpdeskSlaPolicy: vi.fn(), listHelpdeskTicketMessages: vi.fn(), createHelpdeskTicketMessage: vi.fn(), addTaskDependency: vi.fn(), removeTaskDependency: vi.fn(), createTaskChecklistItem: vi.fn(), updateTaskChecklistItem: vi.fn(), removeTaskChecklistItem: vi.fn(), listAutomationRules: vi.fn(), listAutomationExecutions: vi.fn(), createAutomationRule: vi.fn(), updateAutomationRule: vi.fn(), removeAutomationRule: vi.fn(), retryAutomationExecution: vi.fn(), loadWorkspace: vi.fn(),
  getPerformanceData: vi.fn(), createPerformanceReview: vi.fn(), actOnPerformanceReview: vi.fn(), createPerformanceGoal: vi.fn(), updatePerformanceGoal: vi.fn(), createCalendarFeed: vi.fn(), revokeCalendarFeed: vi.fn(), getGoogleCalendarConnection: vi.fn(), startGoogleCalendarConnection: vi.fn(), syncGoogleCalendar: vi.fn(), disconnectGoogleCalendar: vi.fn(), uploadHelpdeskTicketAttachment: vi.fn(), downloadHelpdeskTicketAttachment: vi.fn(),
  getAnalyticsSummary: vi.fn(), listNotifications: vi.fn(), markNotificationRead: vi.fn(), restoreSession: vi.fn(),
  openNotificationSocket: vi.fn(),
  listEmployees: vi.fn(), listTasks: vi.fn(), createEmployee: vi.fn(), resetEmployeePassword: vi.fn(), createTask: vi.fn(),
  performTaskAction: vi.fn(), logout: vi.fn(), getSession: vi.fn(() => null), saveSession: vi.fn(), clearSession: vi.fn(),
}))

const organization = { id: 'org-1', name: 'Northstar Studio', membership_role: 'MANAGER' }
const employee = { id: 'emp-1', email: 'sam@example.com', employee_code: 'E-104', designation: 'Designer', status: 'ACTIVE' }
const task = { id: 'task-1', title: 'Prepare launch review', status: 'ASSIGNED', priority: 'HIGH', assigned_to_id: 'emp-1', assigned_to_name: 'Sam Rivera' }

beforeEach(() => {
  vi.clearAllMocks()
  window.history.replaceState({}, '', '/')
  api.login.mockResolvedValue({ access: 'access-token', refresh: 'refresh-token' })
  api.restoreSession.mockResolvedValue(null)
  api.listOrganizations.mockResolvedValue([organization])
  api.loadWorkspace.mockResolvedValue({
    employees: [employee], tasks: [task], memberships: [], invitations: [],
    departments: [{ id: 'dept-1', name: 'Operations' }], teams: [{ id: 'team-1', name: 'Delivery' }],
    projects: [{ id: 'project-1', name: 'Launch' }],
  })
  api.getAnalyticsSummary.mockResolvedValue({
    people_count: 3, total_tasks: 7, pending_approvals: 2,
    task_counts: { ASSIGNED: 2, APPROVED: 5 },
    overdue_task_count: 1, completed_task_count: 4, on_time_completion_count: 3,
    on_time_completion_rate: 75, daily_completed_task_counts: [{ date: '2026-12-23', count: 4 }],
    review_decision_count: 5, average_review_turnaround_hours: 2.7, rework_count: 1,
  })
  api.listNotifications.mockResolvedValue({ unread_count: 0, results: [] })
  api.listAutomationRules.mockResolvedValue([])
  api.listAutomationExecutions.mockResolvedValue([])
  api.getPerformanceData.mockResolvedValue({ performance_reviews: [], performance_goals: [] })
  api.getGoogleCalendarConnection.mockResolvedValue({ connected: false })
  api.createInvitation.mockResolvedValue({ id: 'invite-1', email: 'new@example.test', role: 'EMPLOYEE', status: 'PENDING', team_id: 'team-1', team_name: 'Delivery', invitation_url: 'https://worksphere.example/accept-invitation#token=one-use-token' })
  api.acceptInvitation.mockResolvedValue({ detail: 'Invitation accepted.', email: 'new@example.test' })
  api.openNotificationSocket.mockReturnValue(null)
  api.createTask.mockResolvedValue(task)
  api.createLeaveRequest.mockResolvedValue({ id: 'leave-2', status: 'PENDING' })
  api.createTimesheet.mockResolvedValue({ id: 'sheet-1', employee_name: 'Sam Rivera', employee_code: 'E-104', period_start: '2026-12-21', period_end: '2026-12-27', status: 'DRAFT', total_minutes: 90, entries: [{ id: 'entry-1', work_date: '2026-12-22', description: 'UI implementation', duration_minutes: 90, billable: true }] })
  api.transitionTimesheet.mockImplementation(async (_token, _org, _id, action, comment = '') => ({ id: 'sheet-1', employee_name: 'Sam Rivera', employee_code: 'E-104', period_start: '2026-12-21', period_end: '2026-12-27', status: action === 'approve' ? 'APPROVED' : action === 'reject' ? 'REJECTED' : 'SUBMITTED', review_comment: comment, total_minutes: 90, entries: [{ id: 'entry-1', work_date: '2026-12-22', description: 'UI implementation', duration_minutes: 90, billable: true }] }))
  api.clockIn.mockResolvedValue({ id: 'attendance-1', employee_code: 'E-104', is_mine: true, started_at: '2026-12-23T12:00:00Z', ended_at: null, duration_seconds: 0 })
  api.clockOut.mockResolvedValue({ id: 'attendance-1', employee_code: 'E-104', is_mine: true, started_at: '2026-12-23T12:00:00Z', ended_at: '2026-12-23T12:30:00Z', duration_seconds: 1800 })
  api.createHelpdeskTicket.mockResolvedValue({ id: 'ticket-1', subject: 'Cannot open reports', description: 'The page shows an error.', status: 'OPEN', is_mine: true, messages: [] })
  api.updateHelpdeskTicket.mockResolvedValue({ id: 'ticket-2', subject: 'Access request', description: 'Need the shared folder.', status: 'IN_PROGRESS', is_mine: false, requester_name: 'Sam Rivera', messages: [] })
  api.createHelpdeskTicketMessage.mockResolvedValue({ id: 'message-1', author_name: 'Manager', body: 'We are checking this.', created_at: '2026-12-23T12:00:00Z' })
  api.createCalendarEvent.mockResolvedValue({ id: 'event-1', team_id: 'team-1', team_name: 'Delivery', title: 'Release planning', description: 'Review scope.', starts_at: '2027-01-15T10:00:00Z', ends_at: '2027-01-15T11:00:00Z' })
  api.createAnnouncement.mockResolvedValue({ id: 'notice-1', title: 'Team update', body: 'Planning starts Monday.', created_by_name: 'Manager', created_at: '2026-12-23T12:00:00Z' })
  api.createAsset.mockResolvedValue({ id: 'asset-1', asset_code: 'LAP-01', name: 'Work laptop', status: 'ASSIGNED' })
  api.uploadEmployeeDocument.mockResolvedValue({ id: 'doc-1', title: 'My certificate', category: 'CERTIFICATION', is_mine: true, file_size: 32 })
  api.createProjectMilestone.mockResolvedValue({ id: 'milestone-1', title: 'Design approved', status: 'IN_PROGRESS' })
  api.updateProjectMilestone.mockResolvedValue({ id: 'milestone-1', title: 'Design approved', status: 'COMPLETED' })
  api.addTaskDependency.mockResolvedValue({ id: 'dependency-1', depends_on_id: 'task-2', depends_on_title: 'Prepare design', depends_on_status: 'APPROVED' })
  api.removeTaskDependency.mockResolvedValue(null)
  api.createTaskChecklistItem.mockResolvedValue({ id: 'item-1', title: 'Run automated tests', is_completed: false, position: 0 })
  api.updateTaskChecklistItem.mockResolvedValue({ id: 'item-1', title: 'Run automated tests', is_completed: true, position: 0 })
  api.removeTaskChecklistItem.mockResolvedValue(null)
  api.markNotificationRead.mockResolvedValue({ id: 'notice-1', read_at: '2026-12-22T10:00:00Z' })
  api.performTaskAction.mockResolvedValue({ ...task, status: 'ACCEPTED' })
})

describe('WorkSphere web app', () => {
  it('lets an employee send a leave request using an organization configured type', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [], projects: [], attendance: [], timesheets: [], leave_types: [{ id: 'leave-type-1', name: 'Personal leave', paid: true, requires_reason: true, half_day_allowed: true }], leave_requests: [], leave_balances: [] })
    api.createLeaveRequest.mockResolvedValue({ id: 'leave-2', leave_type_name: 'Personal leave', employee_name: 'Sam Rivera', employee_code: 'E-104', start_date: '2026-12-30', end_date: '2026-12-30', requested_days: 1, status: 'PENDING', reason: 'Family appointment', paid: true })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'employee@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Leave' }))
    await user.selectOptions(screen.getByLabelText('Leave type'), 'leave-type-1')
    await user.type(screen.getByLabelText('Leave start date'), '2026-12-30')
    await user.type(screen.getByLabelText('Leave end date'), '2026-12-30')
    await user.type(screen.getByLabelText('Leave reason'), 'Family appointment')
    await user.click(screen.getByRole('button', { name: 'Submit leave request' }))
    expect(await screen.findByText('PENDING')).toBeInTheDocument()
    expect(api.createLeaveRequest).toHaveBeenCalledWith('access-token', 'org-1', expect.objectContaining({ leave_type_id: 'leave-type-1', reason: 'Family appointment' }))
  })

  it('lets a manager assign a configured shift pattern to a team employee', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [], projects: [], attendance: [], timesheets: [], shift_patterns: [{ id: 'shift-1', name: 'Early shift', start_time: '08:30:00', end_time: '17:00:00', break_minutes: 45, workdays: [0, 1, 2, 3, 4], crosses_midnight: false }], shift_assignments: [] })
    api.createShiftAssignment.mockResolvedValue({ id: 'assignment-1', employee_id: 'emp-1', employee_name: 'Sam Rivera', employee_code: 'E-104', shift_pattern_id: 'shift-1', shift_name: 'Early shift', start_time: '08:30:00', end_time: '17:00:00', break_minutes: 45, workdays: [0, 1, 2, 3, 4], effective_from: '2026-12-23', effective_to: null })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Shifts' }))
    await user.selectOptions(screen.getByLabelText('Shift employee'), 'emp-1')
    await user.selectOptions(screen.getByLabelText('Shift pattern'), 'shift-1')
    await user.type(screen.getByLabelText('Shift effective from'), '2026-12-23')
    await user.click(screen.getByRole('button', { name: 'Assign shift' }))
    expect(await screen.findByText('Early shift')).toBeInTheDocument()
    expect(api.createShiftAssignment).toHaveBeenCalledWith('access-token', 'org-1', expect.objectContaining({ employee_id: 'emp-1', shift_pattern_id: 'shift-1' }))
  })

  it('lets a manager approve a team attendance correction', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [], projects: [], attendance: [{ id: 'att-1', employee_name: 'Sam Rivera', employee_code: 'E-104', is_mine: false, started_at: '2026-12-22T09:00:00Z', ended_at: '2026-12-22T17:00:00Z', duration_seconds: 28800 }], attendance_corrections: [{ id: 'correction-1', employee_name: 'Sam Rivera', employee_code: 'E-104', attendance_record_id: 'att-1', attendance_started_at: '2026-12-22T09:00:00Z', attendance_ended_at: '2026-12-22T17:00:00Z', requested_started_at: '2026-12-22T08:45:00Z', requested_ended_at: '2026-12-22T16:55:00Z', reason: 'Forgot to clock in', status: 'PENDING' }], timesheets: [], leave_types: [], leave_requests: [], leave_balances: [] })
    api.transitionAttendanceCorrection.mockResolvedValue({ id: 'correction-1', employee_name: 'Sam Rivera', employee_code: 'E-104', attendance_record_id: 'att-1', attendance_started_at: '2026-12-22T08:45:00Z', attendance_ended_at: '2026-12-22T16:55:00Z', requested_started_at: '2026-12-22T08:45:00Z', requested_ended_at: '2026-12-22T16:55:00Z', reason: 'Forgot to clock in', status: 'APPROVED' })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Attendance' }))
    await user.click(screen.getByRole('button', { name: 'Approve correction' }))
    expect(await screen.findByText('APPROVED')).toBeInTheDocument()
    expect(api.transitionAttendanceCorrection).toHaveBeenCalledWith('access-token', 'org-1', 'correction-1', 'approve', '')
  })

  it('shows configured leave balances and lets a manager review a team request', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [{ id: 'team-1', name: 'Delivery' }], projects: [], attendance: [], timesheets: [], leave_types: [{ id: 'leave-type-1', name: 'Personal leave', paid: true, annual_allowance_days: '20.00', requires_reason: true, half_day_allowed: true }], leave_requests: [{ id: 'leave-1', employee_name: 'Sam Rivera', employee_code: 'E-104', leave_type_id: 'leave-type-1', leave_type_name: 'Personal leave', start_date: '2026-12-30', end_date: '2026-12-31', requested_days: 2, status: 'PENDING', reason: 'Family appointment' }], leave_balances: [{ leave_type_id: 'leave-type-1', leave_type_name: 'Personal leave', allowance_days: '20.00', used_days: '2.00', remaining_days: '18.00', paid: true }] })
    api.transitionLeaveRequest.mockResolvedValue({ id: 'leave-1', employee_name: 'Sam Rivera', employee_code: 'E-104', leave_type_name: 'Personal leave', start_date: '2026-12-30', end_date: '2026-12-31', requested_days: 2, status: 'APPROVED', reason: 'Family appointment' })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Leave' }))
    expect(await screen.findByText(/18.00 days remaining/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Approve leave' }))
    expect(await screen.findByText('APPROVED')).toBeInTheDocument()
  })

  it('lets an employee correct and resubmit a rejected timesheet from the browser', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [{ id: 'team-1', name: 'Delivery' }], projects: [{ id: 'project-1', name: 'Launch' }], attendance: [], timesheets: [{ id: 'sheet-rejected', employee_name: 'Sam Rivera', employee_code: 'E-104', period_start: '2026-12-21', period_end: '2026-12-27', status: 'REJECTED', review_comment: 'Please correct duration', total_minutes: 60, entries: [{ id: 'entry-1', work_date: '2026-12-22', project_id: 'project-1', description: 'UI implementation', duration_minutes: 60, billable: false }] }] })
    api.updateTimesheet.mockResolvedValue({ id: 'sheet-rejected', employee_name: 'Sam Rivera', employee_code: 'E-104', period_start: '2026-12-21', period_end: '2026-12-27', status: 'DRAFT', total_minutes: 90, entries: [{ id: 'entry-2', work_date: '2026-12-22', project_id: 'project-1', description: 'UI implementation corrected', duration_minutes: 90, billable: false }] })
    api.transitionTimesheet.mockResolvedValue({ id: 'sheet-rejected', employee_name: 'Sam Rivera', employee_code: 'E-104', period_start: '2026-12-21', period_end: '2026-12-27', status: 'SUBMITTED', total_minutes: 90, entries: [{ id: 'entry-2', work_date: '2026-12-22', project_id: 'project-1', description: 'UI implementation corrected', duration_minutes: 90, billable: false }] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'employee@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Timesheets' }))
    await user.click(screen.getByRole('button', { name: 'Edit correction' }))
    await user.clear(screen.getByLabelText('Timesheet description'))
    await user.type(screen.getByLabelText('Timesheet description'), 'UI implementation corrected')
    await user.clear(screen.getByLabelText('Duration in minutes'))
    await user.type(screen.getByLabelText('Duration in minutes'), '90')
    await user.click(screen.getByRole('button', { name: 'Save correction' }))
    expect(await screen.findByText('DRAFT')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Submit timesheet' }))
    expect(await screen.findByText('SUBMITTED')).toBeInTheDocument()
    expect(api.updateTimesheet).toHaveBeenCalledWith('access-token', 'org-1', 'sheet-rejected', expect.objectContaining({ entries: [expect.objectContaining({ duration_minutes: 90 })] }))
  })

  it('lets an employee submit a timesheet and a manager approve the team submission', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [{ id: 'team-1', name: 'Delivery' }], projects: [{ id: 'project-1', name: 'Launch' }], attendance: [], timesheets: [] })
    api.createLeaveRequest.mockResolvedValue({ id: 'leave-2', status: 'PENDING' })
  api.createTimesheet.mockResolvedValueOnce({ id: 'sheet-1', employee_name: 'Sam Rivera', employee_code: 'E-104', period_start: '2026-12-21', period_end: '2026-12-27', status: 'DRAFT', total_minutes: 90, entries: [{ id: 'entry-1', work_date: '2026-12-22', description: 'UI implementation', duration_minutes: 90, billable: true }] })
    api.transitionTimesheet.mockResolvedValueOnce({ id: 'sheet-1', employee_name: 'Sam Rivera', employee_code: 'E-104', period_start: '2026-12-21', period_end: '2026-12-27', status: 'SUBMITTED', total_minutes: 90, entries: [{ id: 'entry-1', work_date: '2026-12-22', description: 'UI implementation', duration_minutes: 90, billable: true }] }).mockResolvedValueOnce({ id: 'sheet-1', employee_name: 'Sam Rivera', employee_code: 'E-104', period_start: '2026-12-21', period_end: '2026-12-27', status: 'APPROVED', total_minutes: 90, entries: [{ id: 'entry-1', work_date: '2026-12-22', description: 'UI implementation', duration_minutes: 90, billable: true }] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Timesheets' }))
    await user.type(screen.getByLabelText('Timesheet period start'), '2026-12-21')
    await user.type(screen.getByLabelText('Timesheet period end'), '2026-12-27')
    await user.type(screen.getByLabelText('Timesheet description'), 'UI implementation')
    await user.clear(screen.getByLabelText('Duration in minutes'))
    await user.type(screen.getByLabelText('Duration in minutes'), '90')
    await user.click(screen.getByRole('button', { name: 'Create draft timesheet' }))
    expect(await screen.findByText(/DRAFT/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Submit timesheet' }))
    await user.click(screen.getByRole('button', { name: 'Approve timesheet' }))
    expect(await screen.findByText(/APPROVED/)).toBeInTheDocument()
  })
  it('lets a manager create an employee login directly without an invitation email', async () => {
    api.createEmployee.mockResolvedValue({ id: 'emp-2', email: 'new@example.test', employee_code: 'EMP-0001', team_id: 'team-1', team_name: 'Delivery', status: 'ACTIVE' })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Employee' }))
    await user.type(screen.getByLabelText('Employee email / login ID'), 'new@example.test')
    await user.type(screen.getByLabelText('Initial password'), 'Strong-employee-passphrase-2026!')
    await user.type(screen.getByLabelText('Designation'), 'Analyst')
    await user.click(screen.getByRole('button', { name: 'Create employee account' }))

    await waitFor(() => expect(api.createEmployee).toHaveBeenCalledWith('access-token', 'org-1', {
      email: 'new@example.test', password: 'Strong-employee-passphrase-2026!', role: 'EMPLOYEE', first_name: '', last_name: '', designation: 'Analyst', team_id: 'team-1',
    }))
    expect(await screen.findByText(/Employee account EMP-0001 created/i)).toBeInTheDocument()
  })

  it('lets a company admin create a manager login directly without email or OTP', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'COMPANY_ADMIN' }])
    api.createEmployee.mockResolvedValue({ id: 'manager-2', email: 'manager.new@example.test', employee_code: 'MGR-0001', team_id: 'team-1', team_name: 'Delivery', status: 'ACTIVE' })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Employee' }))
    await user.selectOptions(screen.getByLabelText('Account role'), 'MANAGER')
    await user.type(screen.getByLabelText('Employee email / login ID'), 'manager.new@example.test')
    await user.type(screen.getByLabelText('First name'), 'Abhishek')
    await user.type(screen.getByLabelText('Last name'), 'Roy')
    await user.type(screen.getByLabelText('Initial password'), 'Strong-manager-passphrase-2026!')
    await user.click(screen.getByRole('button', { name: 'Create manager account' }))
    await waitFor(() => expect(api.createEmployee).toHaveBeenCalledWith('access-token', 'org-1', {
      email: 'manager.new@example.test', password: 'Strong-manager-passphrase-2026!', role: 'MANAGER', first_name: 'Abhishek', last_name: 'Roy', designation: '', team_id: 'team-1',
    }))
    expect(await screen.findByText(/Manager account MGR-0001 created/i)).toBeInTheDocument()
  })

  it('lets a manager draft and share a scoped performance review', async () => {
    api.createPerformanceReview.mockResolvedValue({ id: 'review-1', status: 'DRAFT' })
    api.getPerformanceData.mockResolvedValue({ performance_reviews: [{ id: 'review-1', employee_name: 'Sam Rivera', employee_id: 'emp-1', period_start: '2026-01-01', period_end: '2026-06-30', rating: 4, summary: 'Strong delivery.', strengths: 'Reliable', development_areas: 'Delegation', status: 'DRAFT' }], performance_goals: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Performance' }))
    await user.selectOptions(await screen.findByLabelText('Review employee'), 'emp-1')
    await user.type(screen.getByLabelText('Review period starts'), '2026-01-01')
    await user.type(screen.getByLabelText('Review period ends'), '2026-06-30')
    await user.type(screen.getByLabelText('Review summary'), 'Strong delivery.')
    await user.click(screen.getByRole('button', { name: 'Save review draft' }))
    expect(await screen.findByText('Strong delivery.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Share with employee' }))
    await waitFor(() => expect(api.actOnPerformanceReview).toHaveBeenCalledWith('access-token', 'org-1', 'review-1', 'share'))
  })

  it('lets an employee acknowledge a shared review and update goal progress', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    api.getPerformanceData.mockResolvedValue({
      performance_reviews: [{ id: 'review-1', employee_name: 'Sam Rivera', period_start: '2026-01-01', period_end: '2026-06-30', rating: 4, summary: 'Shared review.', status: 'SHARED' }],
      performance_goals: [{ id: 'goal-1', employee_name: 'Sam Rivera', title: 'Complete training', description: '', start_date: '2026-01-01', due_date: '2026-06-30', progress: 25, status: 'ACTIVE' }],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'employee@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Performance' }))
    await user.click(await screen.findByRole('button', { name: 'Acknowledge review' }))
    await waitFor(() => expect(api.actOnPerformanceReview).toHaveBeenCalledWith('access-token', 'org-1', 'review-1', 'acknowledge'))
    fireEvent.change(screen.getByLabelText('Goal progress Complete training'), { target: { value: '80' } })
    await user.click(screen.getByRole('button', { name: 'Save progress' }))
    await waitFor(() => expect(api.updatePerformanceGoal).toHaveBeenCalledWith('access-token', 'org-1', 'goal-1', { progress: 80 }))
  })

  it('lets an invited employee accept an invitation and create a password', async () => {
    const user = userEvent.setup()
    render(<InvitationAcceptView token="single-use-token" onAccept={api.acceptInvitation} />)
    await user.type(screen.getByLabelText(/create password/i), 'Invitee-passphrase-84!')
    await user.click(screen.getByRole('button', { name: 'Accept invitation' }))

    await waitFor(() => expect(api.acceptInvitation).toHaveBeenCalledWith('single-use-token', 'Invitee-passphrase-84!'))
    expect(await screen.findByRole('heading', { name: 'Invitation accepted' })).toBeInTheDocument()
  })

  it('opens the invitation acceptance screen from the emailed single-use link', async () => {
    window.history.replaceState({}, '', '/accept-invitation#token=single-use-token')
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/create password/i), 'Invitee-passphrase-84!')
    await user.click(screen.getByRole('button', { name: 'Accept invitation' }))

    await waitFor(() => expect(api.acceptInvitation).toHaveBeenCalledWith('single-use-token', 'Invitee-passphrase-84!'))
    expect(await screen.findByRole('heading', { name: 'Invitation accepted' })).toBeInTheDocument()
  })

  it('shows concise module guidance and updates it when navigation changes', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))

    expect(await screen.findByRole('heading', { name: 'What you can do' })).toBeInTheDocument()
    expect(screen.getByText('OVERVIEW')).toBeInTheDocument()
    expect(screen.getByText(/see team workload, active work, and tasks waiting for review/i)).toBeInTheDocument()

    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Employee' }))
    expect(await screen.findByText('PEOPLE')).toBeInTheDocument()
    expect(screen.getByText(/add verified employees and manage their team profiles/i)).toBeInTheDocument()

    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    expect(await screen.findByText('TASKS')).toBeInTheDocument()
    expect(screen.getByText(/assign work, set a due date, and track progress/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /open approvals/i })).toBeInTheDocument()
  })

  it('logs in and renders live organization task data', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('Northstar Studio')).toBeInTheDocument()
    expect(await screen.findByText('Prepare launch review')).toBeInTheDocument()
    expect(api.login).toHaveBeenCalledWith('manager@example.com', 'Secret-passphrase-22!')
    expect(api.loadWorkspace).toHaveBeenCalledWith('access-token', 'org-1', true, true, true, false, false)
  })

  it('creates a team project from the Projects module and shows the saved project', async () => {
    const team = { id: 'team-1', name: 'Delivery' }
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [task], memberships: [], teams: [team], projects: [] })
    api.createProject.mockResolvedValue({
      id: 'project-1', name: 'Onboarding refresh', team_id: team.id, team_name: team.name,
      description: 'Deliver the new employee flow.', status: 'ACTIVE', start_date: '2026-12-01', due_date: '2027-01-15',
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Projects' }))
    await user.click(screen.getByText('Create project', { selector: 'strong' }))
    await user.type(screen.getByLabelText('Project name'), 'Onboarding refresh')
    await user.selectOptions(screen.getByLabelText('Team'), 'team-1')
    await user.type(screen.getByLabelText('Description'), 'Deliver the new employee flow.')
    await user.selectOptions(screen.getByLabelText('Project status'), 'ACTIVE')
    await user.type(screen.getByLabelText('Start date'), '2026-12-01')
    await user.type(screen.getByLabelText('Due date'), '2027-01-15')
    await user.click(screen.getByRole('button', { name: 'Create project' }))

    await waitFor(() => expect(api.createProject).toHaveBeenCalledWith('access-token', 'org-1', {
      name: 'Onboarding refresh', description: 'Deliver the new employee flow.', team_id: 'team-1',
      status: 'ACTIVE', start_date: '2026-12-01', due_date: '2027-01-15',
    }))
    expect(await screen.findByRole('heading', { name: 'Onboarding refresh' })).toBeInTheDocument()
    expect(within(screen.getByRole('listitem')).getByText('Delivery')).toBeInTheDocument()
  })

  it('shows project completion progress based on linked tasks', async () => {
    api.loadWorkspace.mockResolvedValue({
      employees: [employee], tasks: [task], memberships: [], teams: [], projects: [{
        id: 'project-1', name: 'Employee onboarding', team_name: 'Delivery', status: 'ACTIVE',
        task_count: 4, completed_task_count: 2, cancelled_task_count: 1, progress_percent: 67,
      }],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Projects' }))

    expect(await screen.findByRole('progressbar', { name: 'Employee onboarding progress' })).toHaveAttribute('value', '67')
    expect(screen.getByText('2 of 3 non-cancelled tasks approved · 1 cancelled')).toBeInTheDocument()
  })

  it('lets a manager add a milestone to a project and shows the saved checkpoint', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [], projects: [{
      id: 'project-1', name: 'Employee onboarding', team_name: 'Delivery', status: 'ACTIVE',
      milestones: [], task_count: 0, completed_task_count: 0, cancelled_task_count: 0, progress_percent: 0,
    }] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Projects' }))
    await user.click(screen.getByText('Add milestone'))
    await user.type(screen.getByLabelText('Milestone title'), 'Design approved')
    await user.selectOptions(screen.getByLabelText('Milestone status'), 'IN_PROGRESS')
    await user.type(screen.getByLabelText('Milestone due date'), '2027-01-15')
    await user.click(screen.getByRole('button', { name: 'Save milestone' }))

    await waitFor(() => expect(api.createProjectMilestone).toHaveBeenCalledWith('access-token', 'org-1', 'project-1', {
      title: 'Design approved', description: '', status: 'IN_PROGRESS', due_date: '2027-01-15',
    }))
    expect(await screen.findByText('Design approved')).toBeInTheDocument()
    const milestoneStatus = screen.getByLabelText('Milestone status for Design approved')
    expect(milestoneStatus).toHaveValue('IN_PROGRESS')
    await user.selectOptions(milestoneStatus, 'COMPLETED')
    await waitFor(() => expect(api.updateProjectMilestone).toHaveBeenCalledWith('access-token', 'org-1', 'project-1', 'milestone-1', { status: 'COMPLETED' }))
    expect(milestoneStatus).toHaveValue('COMPLETED')
  })

  it('lets a manager add a prerequisite to another task in the same project', async () => {
    const projectTasks = [
      { ...task, title: 'Build onboarding', project_id: 'project-1', project_name: 'Employee onboarding', dependencies: [] },
      { id: 'task-2', title: 'Prepare design', project_id: 'project-1', status: 'APPROVED', priority: 'MEDIUM', assigned_to_id: 'emp-1', dependencies: [] },
    ]
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: projectTasks, memberships: [], teams: [], projects: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    await user.selectOptions(screen.getByLabelText('Prerequisite for Build onboarding'), 'task-2')
    await user.click(screen.getByRole('button', { name: 'Add dependency' }))

    await waitFor(() => expect(api.addTaskDependency).toHaveBeenCalledWith('access-token', 'org-1', 'task-1', 'task-2'))
    expect(screen.queryByText(/Waiting for .* prerequisite task/)).not.toBeInTheDocument()
  })

  it('shows employee task blockers and disables start until prerequisites are approved', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [{
      ...task, status: 'ACCEPTED', project_id: 'project-1',
      dependencies: [{ id: 'dependency-1', depends_on_id: 'task-2', depends_on_title: 'Prepare design', depends_on_status: 'IN_PROGRESS' }],
      blocked_by_dependencies: true, unmet_dependency_count: 1,
    }], memberships: [], teams: [], projects: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'employee@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))

    expect(await screen.findByText('Waiting for 1 prerequisite task to be approved.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start task' })).toBeDisabled()
    expect(screen.getByText('Prepare design')).toBeInTheDocument()
  })

  it('lets a manager define checklist items before the task is accepted', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [{
      ...task, status: 'ASSIGNED', checklist_items: [],
    }], memberships: [], teams: [], projects: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    await user.click(screen.getByText('Add checklist item'))
    await user.type(screen.getByLabelText('Checklist item title'), 'Run automated tests')
    await user.click(screen.getByRole('button', { name: 'Save checklist item' }))

    await waitFor(() => expect(api.createTaskChecklistItem).toHaveBeenCalledWith('access-token', 'org-1', 'task-1', 'Run automated tests'))
    expect(await screen.findByText(/Run automated tests/)).toBeInTheDocument()
  })

  it('lets the assigned employee check off work and keeps submission disabled until done', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [{
      ...task, status: 'IN_PROGRESS', checklist_items: [{ id: 'item-1', title: 'Run automated tests', is_completed: false, position: 0 }],
    }], memberships: [], teams: [], projects: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'employee@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    const checkItem = screen.getByRole('checkbox', { name: 'Complete checklist item: Run automated tests' })
    expect(screen.getByRole('button', { name: 'Submit for review' })).toBeDisabled()
    await user.click(checkItem)

    await waitFor(() => expect(api.updateTaskChecklistItem).toHaveBeenCalledWith('access-token', 'org-1', 'task-1', 'item-1', true))
    expect(checkItem).toBeChecked()
  })

  it('gives managers an employee-by-employee task tracking overview', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [task], memberships: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))

    expect(await screen.findByRole('heading', { name: 'Employee work' })).toBeInTheDocument()
    expect(await screen.findByText('Sam Rivera')).toBeInTheDocument()
    expect(await screen.findByText('Prepare launch review')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /assign work/i })).toBeInTheDocument()
  })

  it('lets a manager assign work with an employee, priority, and due date', async () => {
    api.createTask.mockResolvedValue({ ...task, id: 'task-2', title: 'Prepare deployment checklist' })
    api.loadWorkspace.mockResolvedValue({
      employees: [employee], tasks: [task], memberships: [], teams: [],
      projects: [{ id: 'project-1', name: 'Employee onboarding', team_name: 'Delivery' }],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    await user.click(screen.getByText('Assign a task'))
    await user.type(screen.getByLabelText('Task title'), 'Prepare deployment checklist')
    await user.selectOptions(screen.getByLabelText('Assignee'), 'emp-1')
    await user.selectOptions(screen.getByLabelText('Project (optional)'), 'project-1')
    await user.selectOptions(screen.getByLabelText('Priority'), 'HIGH')
    await user.type(screen.getByLabelText('Due date'), '2026-12-30T17:00')
    await user.click(screen.getByRole('button', { name: 'Assign task' }))

    await waitFor(() => expect(api.createTask).toHaveBeenCalledWith('access-token', 'org-1', expect.objectContaining({
      title: 'Prepare deployment checklist',
      assigned_to_id: 'emp-1',
      project_id: 'project-1',
      priority: 'HIGH',
      deadline: new Date('2026-12-30T17:00').toISOString(),
    })))
  })

  it('filters live task cards by search text, employee and workflow status', async () => {
    const secondEmployee = { id: 'emp-2', email: 'lee@example.com', employee_code: 'EMP-0002', first_name: 'Lee', last_name: 'Park', status: 'ACTIVE' }
    api.loadWorkspace.mockResolvedValue({
      employees: [employee, secondEmployee],
      tasks: [task, { id: 'task-2', title: 'Review supplier invoice', status: 'SUBMITTED_FOR_REVIEW', priority: 'MEDIUM', assigned_to_id: 'emp-2', assigned_to_name: 'Lee Park' }],
      memberships: [],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Showing 2 of 2 tasks')
    await user.selectOptions(screen.getByLabelText('Employee filter'), 'emp-2')
    expect(screen.getByRole('heading', { name: 'Review supplier invoice' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Prepare launch review' })).not.toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Task status'), 'ASSIGNED')
    expect(screen.getByText('No tasks match these filters')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Clear filters' }))
    await user.type(screen.getByLabelText('Search tasks'), 'launch')
    expect(screen.getByRole('heading', { name: 'Prepare launch review' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Review supplier invoice' })).not.toBeInTheDocument()
  })

  it('assigns work from a saved task template', async () => {
    api.loadWorkspace.mockResolvedValue({
      employees: [employee], tasks: [], memberships: [], teams: [], projects: [],
      task_templates: [{ id: 'template-1', name: 'Release checklist', team_id: 'team-1', title: 'Prepare release', description: 'Complete release steps.', priority: 'HIGH', checklist_items: ['Run tests'] }],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    await user.click(screen.getByText('Assign a task'))
    await user.selectOptions(screen.getByLabelText('Task template'), 'template-1')
    await user.selectOptions(screen.getByLabelText('Assignee'), 'emp-1')
    await user.click(screen.getByRole('button', { name: 'Assign task' }))

    await waitFor(() => expect(api.createTask).toHaveBeenCalledWith('access-token', 'org-1', expect.objectContaining({
      template_id: 'template-1', title: 'Prepare release', assigned_to_id: 'emp-1', priority: 'HIGH',
    })))
  })

  it('lets a manager save a team template with reusable checklist steps', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], projects: [], teams: [{ id: 'team-1', name: 'Delivery' }], task_templates: [] })
    api.createTaskTemplate.mockResolvedValue({ id: 'template-1', name: 'Release', team_id: 'team-1', team_name: 'Delivery', title: 'Prepare release', checklist_items: [{ id: 'item-1', title: 'Run tests' }] })
    api.updateTaskTemplate.mockResolvedValue({ id: 'template-1', name: 'Release', team_id: 'team-1', team_name: 'Delivery', title: 'Prepare release', priority: 'URGENT', checklist_items: [{ id: 'item-1', title: 'Run tests' }] })
    api.removeTaskTemplate.mockResolvedValue(null)
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    await user.click(screen.getByText('Task templates'))
    await user.type(screen.getByLabelText('Template name'), 'Release')
    await user.selectOptions(screen.getByLabelText('Team'), 'team-1')
    await user.type(screen.getByLabelText('Default task title'), 'Prepare release')
    await user.type(screen.getByLabelText('Checklist steps'), 'Run tests')
    await user.click(screen.getByRole('button', { name: 'Save template' }))

    await waitFor(() => expect(api.createTaskTemplate).toHaveBeenCalledWith('access-token', 'org-1', expect.objectContaining({
      name: 'Release', team_id: 'team-1', title: 'Prepare release', checklist_titles: ['Run tests'],
    })))
    expect(await screen.findByText('1 saved')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Edit' }))
    await user.selectOptions(screen.getByLabelText('Default priority'), 'URGENT')
    await user.click(screen.getByRole('button', { name: 'Update template' }))
    await waitFor(() => expect(api.updateTaskTemplate).toHaveBeenCalledWith('access-token', 'org-1', 'template-1', expect.objectContaining({ priority: 'URGENT' })))
    await user.click(screen.getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(api.removeTaskTemplate).toHaveBeenCalledWith('access-token', 'org-1', 'template-1'))
    expect(await screen.findByText('0 saved')).toBeInTheDocument()
  })

  it('lets an employee clock in and clock out from the browser attendance module', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [], projects: [], attendance: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'employee@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Attendance' }))
    await user.click(await screen.findByRole('button', { name: 'Clock in' }))
    await waitFor(() => expect(api.clockIn).toHaveBeenCalledWith('access-token', 'org-1'))
    expect(await screen.findByRole('button', { name: 'Clock out' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Clock out' }))
    await waitFor(() => expect(api.clockOut).toHaveBeenCalledWith('access-token', 'org-1'))
    expect(await screen.findByText(/30 minutes/i)).toBeInTheDocument()
  })

  it('summarizes and filters manager attendance by employee and open state', async () => {
    api.loadWorkspace.mockResolvedValue({
      employees: [employee], tasks: [], memberships: [], teams: [], projects: [], task_templates: [], attendance: [
        { id: 'att-1', employee_name: 'Sam Rivera', employee_code: 'E-104', is_mine: false, started_at: '2026-12-23T09:00:00Z', ended_at: null, duration_seconds: 3600 },
        { id: 'att-2', employee_name: 'Lee Park', employee_code: 'E-105', is_mine: false, started_at: '2026-12-23T08:00:00Z', ended_at: '2026-12-23T08:30:00Z', duration_seconds: 1800 },
        { id: 'att-3', employee_name: 'Manager', employee_code: 'M-100', is_mine: true, started_at: '2026-12-23T09:30:00Z', ended_at: null, duration_seconds: 1800 },
      ],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Attendance' }))

    expect(await screen.findByText('2 currently clocked in')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Showing 3 of 3 attendance records')
    await user.type(screen.getByLabelText('Search attendance'), 'Lee Park')
    expect(screen.getByText('Showing 1 of 3 attendance records')).toBeInTheDocument()
    expect(screen.getByText(/Lee Park/)).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Attendance status'), 'OPEN')
    expect(screen.getByRole('status')).toHaveTextContent('Showing 0 of 3 attendance records')
  })

  it('shows scheduled attendance reconciliation and clearly labels it informational', async () => {
    api.loadWorkspace.mockResolvedValue({
      employees: [employee], tasks: [], memberships: [], teams: [], projects: [], attendance: [],
      attendance_summary: { month: '2026-12', results: [{ employee_id: 'emp-1', employee_name: 'Sam Rivera', employee_code: 'E-104', scheduled_days: 20, attended_scheduled_days: 18, missed_scheduled_days: 2, scheduled_seconds: 252000, total_seconds: 230400, shortfall_seconds: 21600, overtime_seconds: 3600 }] },
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Attendance' }))
    expect(await screen.findByRole('heading', { name: 'Shift attendance reconciliation · 2026-12' })).toBeInTheDocument()
    expect(screen.getByText('2 scheduled days without a record')).toBeInTheDocument()
    expect(screen.getByText(/does not calculate payroll or determine legal overtime entitlements/i)).toBeInTheDocument()
  })

  it('lets an employee create a private helpdesk ticket', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [], projects: [], attendance: [], helpdesk_tickets: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'employee@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Helpdesk' }))
    await user.type(screen.getByLabelText('Ticket subject'), 'Cannot open reports')
    await user.type(screen.getByLabelText('Ticket description'), 'The page shows an error.')
    await user.click(screen.getByRole('button', { name: 'Submit ticket' }))

    await waitFor(() => expect(api.createHelpdeskTicket).toHaveBeenCalledWith('access-token', 'org-1', {
      subject: 'Cannot open reports', description: 'The page shows an error.',
    }))
    expect(await screen.findByRole('heading', { name: 'Cannot open reports' })).toBeInTheDocument()
  })

  it('lets a manager update a team ticket and reply inside its scoped thread', async () => {
    api.loadWorkspace.mockResolvedValue({
      employees: [employee], tasks: [], memberships: [], teams: [], projects: [], attendance: [],
      helpdesk_tickets: [{ id: 'ticket-2', subject: 'Access request', description: 'Need the shared folder.', status: 'OPEN', is_mine: false, requester_name: 'Sam Rivera', messages: [] }],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Helpdesk' }))
    await user.selectOptions(screen.getByLabelText('Ticket status for Access request'), 'IN_PROGRESS')
    await waitFor(() => expect(api.updateHelpdeskTicket).toHaveBeenCalledWith('access-token', 'org-1', 'ticket-2', { status: 'IN_PROGRESS' }))
    await user.type(screen.getByLabelText('Reply to Access request'), 'We are checking this.')
    await user.click(screen.getByRole('button', { name: 'Send reply' }))
    await waitFor(() => expect(api.createHelpdeskTicketMessage).toHaveBeenCalledWith('access-token', 'org-1', 'ticket-2', 'We are checking this.'))
  })

  it('lets Company Admin configure helpdesk SLA targets and see ticket deadlines', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'COMPANY_ADMIN' }])
    api.loadWorkspace.mockResolvedValue({
      employees: [employee], tasks: [], memberships: [], teams: [], projects: [], attendance: [],
      helpdesk_sla_policy: null,
      helpdesk_tickets: [{ id: 'ticket-sla', subject: 'Access request', description: 'Need access.', status: 'OPEN', is_mine: false, first_response_due_at: '2027-01-01T12:00:00Z', resolution_due_at: '2027-01-02T12:00:00Z', messages: [] }],
    })
    api.updateHelpdeskSlaPolicy.mockResolvedValue({ first_response_hours: 6, resolution_hours: 36 })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'admin@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Helpdesk' }))
    expect(await screen.findByLabelText('SLA details for Access request')).toBeInTheDocument()
    await user.clear(screen.getByLabelText('First response target in hours'))
    await user.type(screen.getByLabelText('First response target in hours'), '6')
    await user.clear(screen.getByLabelText('Resolution target in hours'))
    await user.type(screen.getByLabelText('Resolution target in hours'), '36')
    await user.click(screen.getByRole('button', { name: 'Save helpdesk targets' }))
    await waitFor(() => expect(api.updateHelpdeskSlaPolicy).toHaveBeenCalledWith('access-token', 'org-1', { first_response_hours: 6, resolution_hours: 36, attachment_retention_days: null }))
  })

  it('lets a manager schedule a team calendar event', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [{ id: 'team-1', name: 'Delivery' }], projects: [], attendance: [], helpdesk_tickets: [], calendar_events: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Calendar' }))
    await user.type(screen.getByLabelText('Event title'), 'Release planning')
    await user.selectOptions(screen.getByLabelText('Event team'), 'team-1')
    await user.type(screen.getByLabelText('Event starts'), '2027-01-15T10:00')
    await user.type(screen.getByLabelText('Event ends'), '2027-01-15T11:00')
    await user.click(screen.getByRole('button', { name: 'Create event' }))

    await waitFor(() => expect(api.createCalendarEvent).toHaveBeenCalledWith('access-token', 'org-1', expect.objectContaining({
      team_id: 'team-1', title: 'Release planning', starts_at: new Date('2027-01-15T10:00').toISOString(),
    })))
    expect(await screen.findByRole('heading', { name: 'Release planning' })).toBeInTheDocument()
  })

  it('creates and revokes a private live calendar subscription link', async () => {
    api.createCalendarFeed.mockResolvedValue({ url: 'https://worksphere.test/calendar/private.ics' })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Calendar' }))
    await user.click(await screen.findByRole('button', { name: 'Create private subscription link' }))
    expect(await screen.findByLabelText('Private calendar subscription URL')).toHaveValue('https://worksphere.test/calendar/private.ics')
    await user.click(screen.getByRole('button', { name: 'Revoke link' }))
    await waitFor(() => expect(api.revokeCalendarFeed).toHaveBeenCalledWith('access-token', 'org-1'))
  })

  it('syncs visible WorkSphere calendar events into a connected Google calendar', async () => {
    api.getGoogleCalendarConnection.mockResolvedValue({ connected: true })
    api.syncGoogleCalendar.mockResolvedValue({ results: { created: 2, updated: 1, deleted: 0 } })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Calendar' }))
    await user.click(await screen.findByRole('button', { name: 'Sync now' }))

    await waitFor(() => expect(api.syncGoogleCalendar).toHaveBeenCalledWith('access-token', 'org-1'))
    expect(await screen.findByRole('status')).toHaveTextContent('2 added, 1 updated, 0 removed')
  })

  it('lets an authorized ticket participant upload a private support attachment', async () => {
    api.uploadHelpdeskTicketAttachment.mockResolvedValue({ id: 'attachment-1', original_filename: 'issue.pdf', file_size: 32 })
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [], memberships: [], teams: [], projects: [], attendance: [], helpdesk_tickets: [{ id: 'ticket-1', subject: 'Access issue', description: 'Screen capture attached.', status: 'OPEN', is_mine: true, attachments: [], messages: [] }] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'employee@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Helpdesk' }))
    const file = new File(['%PDF-1.4 test'], 'issue.pdf', { type: 'application/pdf' })
    await user.upload(await screen.findByLabelText('Attachment for Access issue'), file)
    await waitFor(() => expect(api.uploadHelpdeskTicketAttachment).toHaveBeenCalledWith('access-token', 'org-1', 'ticket-1', file))
    expect(await screen.findByText(/issue\.pdf/)).toBeInTheDocument()
  })

  it('lets a manager create an employee login with an employee ID and initial password', async () => {
    const createdEmployee = { id: 'emp-2', user_id: 'user-2', email: 'new.employee@example.com', employee_code: 'EMP-0001', designation: 'Analyst', status: 'ACTIVE' }
    api.createEmployee.mockResolvedValue(createdEmployee)
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Employee' }))
    expect(await screen.findByRole('heading', { name: 'Employees' })).toBeInTheDocument()
    await user.click(screen.getByText('Create employee account', { selector: 'strong' }))
    await user.type(screen.getByLabelText('Employee email / login ID'), 'new.employee@example.com')
    await user.type(screen.getByLabelText('First name'), 'New')
    await user.type(screen.getByLabelText('Last name'), 'Employee')
    await user.type(screen.getByLabelText(/Initial password/), 'Secure-Employee-983!')
    await user.type(screen.getByLabelText('Designation'), 'Analyst')
    await user.click(screen.getByRole('button', { name: 'Create employee account' }))

    await waitFor(() => expect(api.createEmployee).toHaveBeenCalledWith('access-token', 'org-1', {
      email: 'new.employee@example.com', password: 'Secure-Employee-983!', first_name: 'New', last_name: 'Employee', designation: 'Analyst', team_id: 'team-1',
    }))
    expect(await screen.findByText('EMP-0001')).toBeInTheDocument()
    expect(screen.queryByLabelText('Employee code')).not.toBeInTheDocument()
  })

  it('prints an employee ID card and completes offboarding after checklist completion', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'COMPANY_ADMIN' }])
    api.loadWorkspace.mockResolvedValue({
      employees: [{ ...employee, user_id: 'user-1' }], memberships: [], invitations: [], teams: [], tasks: [], projects: [],
      employee_lifecycle_checklists: [{ id: 'checklist-1', employee: 'emp-1', employee_name: 'Sam Rivera', kind: 'OFFBOARDING', status: 'COMPLETED', items: [] }],
      employee_lifecycle_checklist_templates: [],
    })
    api.offboardEmployee.mockResolvedValue({ ...employee, user_id: 'user-1', status: 'INACTIVE', offboarded_at: '2026-12-24T10:00:00Z' })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'admin@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Employee' }))
    await user.click(screen.getByRole('button', { name: 'View / print' }))
    const card = screen.getByRole('region', { name: 'Employee ID card' })
    expect(within(card).getByText('E-104')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Export audit history' })).toHaveAttribute('href', '/api/v1/organizations/org-1/audit-events/export/')
    await user.click(within(card).getByRole('button', { name: 'Close' }))
    await user.click(screen.getByRole('button', { name: 'Complete offboarding and deactivate access' }))
    await waitFor(() => expect(api.offboardEmployee).toHaveBeenCalledWith('access-token', 'org-1', 'emp-1', 'checklist-1'))
    expect(await screen.findByText('Employee access deactivated after the completed offboarding checklist.')).toBeInTheDocument()
  })

  it('requires a manager to choose a team when the manager owns multiple teams', async () => {
    api.loadWorkspace.mockResolvedValue({
      employees: [employee], tasks: [], memberships: [], projects: [], invitations: [],
      teams: [{ id: 'team-1', name: 'Delivery' }, { id: 'team-2', name: 'Quality' }],
    })
    api.createEmployee.mockResolvedValue({ id: 'emp-2', email: 'new@example.test', employee_code: 'EMP-0001', status: 'ACTIVE' })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Employee' }))
    await user.click(screen.getByText('Create employee account', { selector: 'strong' }))
    await user.type(screen.getByLabelText('Employee email / login ID'), 'new@example.test')
    await user.type(screen.getByLabelText(/Initial password/), 'Secure-Employee-983!')
    expect(screen.getByRole('button', { name: 'Create employee account' })).toBeDisabled()
    await user.selectOptions(screen.getByLabelText('Employee managed team'), 'team-2')
    await user.click(screen.getByRole('button', { name: 'Create employee account' }))

    await waitFor(() => expect(api.createEmployee).toHaveBeenCalledWith('access-token', 'org-1', {
      email: 'new@example.test', password: 'Secure-Employee-983!', first_name: '', last_name: '', designation: '', team_id: 'team-2',
    }))
  })

  it('searches employees by identity and narrows the directory by status', async () => {
    const secondEmployee = { id: 'emp-2', email: 'lee@example.com', employee_code: 'EMP-0002', first_name: 'Lee', last_name: 'Park', designation: 'Analyst', status: 'INACTIVE' }
    api.loadWorkspace.mockResolvedValue({ employees: [employee, secondEmployee], tasks: [], memberships: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Employee' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Showing 2 of 2 employees')
    await user.selectOptions(screen.getByLabelText('Employee status'), 'ACTIVE')
    expect(screen.getAllByText('sam@example.com')).toHaveLength(2)
    expect(screen.queryAllByText('lee@example.com')).toHaveLength(0)
    await user.selectOptions(screen.getByLabelText('Employee status'), '')
    await user.type(screen.getByLabelText('Search employees'), 'EMP-0002')
    expect(screen.getAllByText('lee@example.com')).toHaveLength(1)
    expect(screen.queryAllByText('sam@example.com')).toHaveLength(0)
  })

  it('gives employees a personal work dashboard with progress by task state', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    api.loadWorkspace.mockResolvedValue({
      employees: [],
      tasks: [
        { ...task, status: 'IN_PROGRESS' },
        { ...task, id: 'task-2', title: 'Submit design notes', status: 'SUBMITTED_FOR_REVIEW' },
      ],
      memberships: [],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'sam@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))

    expect(await screen.findByRole('heading', { name: /my work/i })).toBeInTheDocument()
    expect(screen.getAllByText('In progress').length).toBeGreaterThan(0)
    expect(screen.getByText('Awaiting review')).toBeInTheDocument()
    expect(await screen.findByText('Prepare launch review')).toBeInTheDocument()
  })

  it('shows an employee their tasks and submits task actions through the API', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'sam@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    await user.click(await screen.findByRole('button', { name: /accept task/i }))
    await waitFor(() => expect(api.performTaskAction).toHaveBeenCalledWith('access-token', 'org-1', 'task-1', 'accept'))
    const progress = screen.getByRole('list', { name: 'Task progress for Prepare launch review' })
    expect(within(progress).getByText('Accepted', { exact: true }).closest('li')).toHaveAttribute('aria-current', 'step')
    expect(screen.queryByRole('button', { name: /employees/i })).not.toBeInTheDocument()
  })

  it('shows managers review actions only for tasks waiting for approval', async () => {
    api.loadWorkspace.mockResolvedValue({
      employees: [employee],
      tasks: [{ ...task, status: 'SUBMITTED_FOR_REVIEW', latest_evidence: 'Deployment checklist is attached.' }],
      memberships: [],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Approvals' }))
    expect(await screen.findByText('Deployment checklist is attached.')).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Task progress for Prepare launch review' })).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Task progress for Prepare launch review' })).getByText('Needs review', { exact: true }).closest('li')).toHaveAttribute('aria-current', 'step')
    expect(screen.getByText('Current step: Needs review')).toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(api.performTaskAction).toHaveBeenCalledWith('access-token', 'org-1', 'task-1', 'approve', { comment: '' }))
  })

  it('explains how an employee moves a task forward after changes are requested', async () => {
    api.listOrganizations.mockResolvedValue([{ ...organization, membership_role: 'EMPLOYEE' }])
    api.loadWorkspace.mockResolvedValue({
      employees: [],
      tasks: [{ ...task, status: 'REJECTED' }],
      memberships: [],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'sam@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))

    expect(await screen.findByText('Changes requested. Update your work and submit new evidence to your manager.')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Task progress for Prepare launch review' })).getByText('In progress', { exact: true }).closest('li')).toHaveAttribute('aria-current', 'step')
  })

  it('loads real manager analytics when the Reports view is opened', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Reports' }))

    expect(await screen.findByRole('heading', { name: 'Reports' })).toBeInTheDocument()
    expect(screen.queryByText('Active sessions')).not.toBeInTheDocument()
    expect(screen.queryByText('Completed session time')).not.toBeInTheDocument()
    expect(api.getAnalyticsSummary).toHaveBeenCalledWith('access-token', 'org-1', 30, {
      start_date: '', end_date: '', department_id: '', team_id: '', employee_id: '', project_id: '', task_status: '',
    })
    expect(screen.getByLabelText('Report period')).toHaveValue('30')
    expect(screen.getByText('Overdue tasks')).toBeInTheDocument()
    expect(screen.getByText('On-time approvals')).toBeInTheDocument()
    expect(screen.getByText('Avg review turnaround')).toBeInTheDocument()
    expect(screen.getByText('2.7h')).toBeInTheDocument()
    expect(screen.getByText('Rework requests')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', '/api/v1/organizations/org-1/analytics/summary/export.csv?period_days=30')
    expect(screen.getByRole('link', { name: 'Download Excel' })).toHaveAttribute('href', '/api/v1/organizations/org-1/analytics/summary/export.xlsx?period_days=30')
    expect(screen.getByRole('link', { name: 'Download PDF' })).toHaveAttribute('href', '/api/v1/organizations/org-1/analytics/summary/export.pdf?period_days=30')
  })

  it('reloads the manager report when its date range changes', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Reports' }))
    await screen.findByRole('heading', { name: 'Reports' })

    await user.selectOptions(screen.getByLabelText('Report period'), '7')

    await waitFor(() => expect(api.getAnalyticsSummary).toHaveBeenLastCalledWith('access-token', 'org-1', 7, {
      start_date: '', end_date: '', department_id: '', team_id: '', employee_id: '', project_id: '', task_status: '',
    }))
    expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', '/api/v1/organizations/org-1/analytics/summary/export.csv?period_days=7')
    expect(screen.getByRole('link', { name: 'Download Excel' })).toHaveAttribute('href', '/api/v1/organizations/org-1/analytics/summary/export.xlsx?period_days=7')
    expect(screen.getByRole('link', { name: 'Download PDF' })).toHaveAttribute('href', '/api/v1/organizations/org-1/analytics/summary/export.pdf?period_days=7')
  })

  it('filters the manager report by custom dates, team and task status', async () => {
    api.loadWorkspace.mockResolvedValue({
      employees: [employee], tasks: [task], memberships: [],
      departments: [{ id: 'dept-1', name: 'Operations' }],
      teams: [{ id: 'team-1', name: 'Delivery' }],
      projects: [{ id: 'project-1', name: 'Launch' }],
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Reports' }))
    await screen.findByRole('heading', { name: 'Reports' })

    await user.selectOptions(screen.getByLabelText('Team filter'), 'team-1')
    await user.selectOptions(screen.getByLabelText('Task status filter'), 'APPROVED')
    await user.selectOptions(screen.getByLabelText('Report period'), 'CUSTOM')
    await user.type(screen.getByLabelText('Start date'), '2026-12-01')
    await user.type(screen.getByLabelText('End date'), '2026-12-23')

    await waitFor(() => expect(api.getAnalyticsSummary).toHaveBeenLastCalledWith('access-token', 'org-1', 'CUSTOM', {
      start_date: '2026-12-01', end_date: '2026-12-23', department_id: '', team_id: 'team-1',
      employee_id: '', project_id: '', task_status: 'APPROVED',
    }))
    expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute(
      'href', '/api/v1/organizations/org-1/analytics/summary/export.csv?start_date=2026-12-01&end_date=2026-12-23&team_id=team-1&task_status=APPROVED',
    )
    expect(screen.getByRole('link', { name: 'Download Excel' })).toHaveAttribute(
      'href', '/api/v1/organizations/org-1/analytics/summary/export.xlsx?start_date=2026-12-01&end_date=2026-12-23&team_id=team-1&task_status=APPROVED',
    )
    expect(screen.getByRole('link', { name: 'Download PDF' })).toHaveAttribute(
      'href', '/api/v1/organizations/org-1/analytics/summary/export.pdf?start_date=2026-12-01&end_date=2026-12-23&team_id=team-1&task_status=APPROVED',
    )
  })

  it('shows the inbox and marks a notification read through the API', async () => {
    api.listNotifications.mockResolvedValue({ unread_count: 1, results: [
      { id: 'notice-1', kind: 'TASK_ASSIGNED', title: 'A task was assigned to you', body: 'Prepare a report', read_at: null },
    ] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: /inbox/i }))
    expect(await screen.findByText('Prepare a report')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /mark as read/i }))

    await waitFor(() => expect(api.markNotificationRead).toHaveBeenCalledWith('access-token', 'org-1', 'notice-1'))
    expect(await screen.findByText('Read')).toBeInTheDocument()
  })

  it('adds notifications delivered through the authenticated live inbox stream', async () => {
    let streamListener
    const socket = {
      addEventListener: vi.fn((eventName, listener) => {
        if (eventName === 'message') streamListener = listener
      }),
      close: vi.fn(),
    }
    api.openNotificationSocket.mockReturnValue(socket)
    const user = userEvent.setup()
    const { unmount } = render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    expect(api.openNotificationSocket).toHaveBeenCalledWith('access-token', 'org-1')

    streamListener({ data: JSON.stringify({
      type: 'notification.created',
      notification: { id: 'notice-live', kind: 'TASK_ASSIGNED', title: 'Task assigned', body: 'Review the launch checklist', read_at: null },
    }) })
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: /inbox/i }))

    expect(await screen.findByText('Review the launch checklist')).toBeInTheDocument()
    unmount()
    expect(socket.close).toHaveBeenCalled()
  })

  it('lets a manager publish an announcement in the browser', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Announcements' }))
    await user.type(screen.getByLabelText(/title/i), 'Team update')
    await user.type(screen.getByLabelText(/announcement message/i), 'Planning starts Monday.')
    await user.click(screen.getByRole('button', { name: /publish announcement/i }))
    await waitFor(() => expect(api.createAnnouncement).toHaveBeenCalledWith('access-token', 'org-1', { title: 'Team update', body: 'Planning starts Monday.' }))
  })

  it('lets a manager register a team asset in the browser', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [{ ...employee, first_name: 'Sam', last_name: 'Rivera' }], tasks: [task], memberships: [], teams: [{ id: 'team-1', name: 'Delivery' }], assets: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Assets' }))
    await user.type(screen.getByLabelText(/asset code/i), 'LAP-01')
    await user.type(screen.getByLabelText(/asset name/i), 'Work laptop')
    await user.type(screen.getByLabelText(/category/i), 'Computer')
    await user.selectOptions(screen.getByLabelText('Team'), 'team-1')
    await user.click(screen.getByRole('button', { name: /register asset/i }))
    await waitFor(() => expect(api.createAsset).toHaveBeenCalledWith('access-token', 'org-1', expect.objectContaining({ asset_code: 'LAP-01', name: 'Work laptop', team_id: 'team-1' })))
  })

  it('lets a manager create and enable a team-scoped task automation rule', async () => {
    api.createAutomationRule.mockResolvedValue({ id: 'rule-1', name: 'Submitted task update', trigger: 'TASK_SUBMITTED', recipient: 'EMPLOYEE', is_enabled: true, team_id: 'team-1' })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Automation' }))
    await user.type(screen.getByLabelText(/rule name/i), 'Submitted task update')
    await user.selectOptions(screen.getByLabelText(/team/i), 'team-1')
    expect(within(screen.getByLabelText(/when this happens/i)).getByRole('option', { name: 'Task started' })).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText(/when this happens/i), 'TASK_SUBMITTED')
    await user.selectOptions(screen.getByLabelText(/notify/i), 'EMPLOYEE')
    await user.type(screen.getByLabelText(/message/i), 'Your work is ready for review.')
    await user.click(screen.getByRole('button', { name: /save automation rule/i }))

    await waitFor(() => expect(api.createAutomationRule).toHaveBeenCalledWith('access-token', 'org-1', {
      name: 'Submitted task update', team_id: 'team-1', trigger: 'TASK_SUBMITTED',
      recipient: 'EMPLOYEE', action: 'IN_APP', message: 'Your work is ready for review.', is_enabled: true,
      lead_time_hours: 24, repeat_every_hours: 24,
    }))
  })

  it('lets a manager choose an overdue reminder repeat interval', async () => {
    api.createAutomationRule.mockResolvedValue({ id: 'rule-deadline', name: 'Overdue reminder', trigger: 'TASK_OVERDUE', recipient: 'EMPLOYEE', is_enabled: true, team_id: 'team-1' })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Automation' }))
    await user.type(screen.getByLabelText(/rule name/i), 'Overdue reminder')
    await user.selectOptions(screen.getByLabelText(/team/i), 'team-1')
    await user.selectOptions(screen.getByLabelText(/when this happens/i), 'TASK_OVERDUE')
    expect(screen.getByLabelText(/repeat overdue reminder every hours/i)).toBeInTheDocument()
    await user.clear(screen.getByLabelText(/repeat overdue reminder every hours/i))
    await user.type(screen.getByLabelText(/repeat overdue reminder every hours/i), '8')
    await user.type(screen.getByLabelText(/message/i), 'This task is past due.')
    await user.click(screen.getByRole('button', { name: /save automation rule/i }))

    await waitFor(() => expect(api.createAutomationRule).toHaveBeenCalledWith('access-token', 'org-1', {
      name: 'Overdue reminder', team_id: 'team-1', trigger: 'TASK_OVERDUE', recipient: 'EMPLOYEE', action: 'IN_APP',
      message: 'This task is past due.', is_enabled: true, lead_time_hours: 24, repeat_every_hours: 8,
    }))
  })

  it('lets an employee upload a private PDF document in the browser', async () => {
    const employeeOrganization = { ...organization, membership_role: 'EMPLOYEE' }
    api.listOrganizations.mockResolvedValue([employeeOrganization])
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [task], memberships: [], employee_documents: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'employee@example.com')
    await user.type(screen.getByLabelText('Password'), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Documents' }))
    await user.type(screen.getByLabelText(/document title/i), 'My certificate')
    const pdf = new File(['%PDF-1.7 employee doc'], 'certificate.pdf', { type: 'application/pdf' })
    await user.upload(screen.getByLabelText(/pdf file/i), pdf)
    expect(screen.getByLabelText(/pdf file/i).files).toHaveLength(1)
    expect(screen.getByLabelText(/document title/i)).toHaveValue('My certificate')
    expect(screen.getByRole('button', { name: /upload document/i })).not.toBeDisabled()
    expect(screen.getByLabelText(/document title/i).closest('form').querySelector(':invalid')).toBeNull()
    await user.click(screen.getByRole('button', { name: /upload document/i }))
    await waitFor(() => expect(api.uploadEmployeeDocument).toHaveBeenCalledWith('access-token', 'org-1', expect.any(FormData)))
    expect(await screen.findByText('My certificate')).toBeInTheDocument()
  })

  it('shows a useful API error when sign in fails', async () => {
    api.login.mockRejectedValue(new Error('Email or password is incorrect.'))
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'wrong@example.com')
    await user.type(screen.getByLabelText('Password'), 'wrong-password')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.')
  })
})
