import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { acceptInvitation, addTaskDependency, analyticsReportExportUrl, cancelInvitation, clearSession, clockIn, clockOut, createAnnouncement, createAsset, createEmployee, createInvitation, deleteEmployeeDocument, downloadEmployeeDocument, listDepartments, listEmployeeDocuments, uploadEmployeeDocument, createHelpdeskTicket, createHelpdeskTicketMessage, getHelpdeskSlaPolicy, updateHelpdeskSlaPolicy, createMembership, createProject, createProjectMilestone, createTaskChecklistItem, createTaskTemplate, createCalendarEvent, getAnalyticsSummary, getSession, listAnnouncements, listAssets, listAttendance, listCalendarEvents, listHelpdeskTickets, listInvitations, listNotifications, listProjects, listTaskTemplates, markNotificationRead, openNotificationSocket, listOrganizations, listTasks, listTimesheets, createTimesheet, updateTimesheet, transitionTimesheet, timesheetExportUrl, listAttendanceMonthlySummary, listAttendanceCorrections, listShiftPatterns, listShiftAssignments, createShiftPattern, createShiftAssignment, createAttendanceCorrection, transitionAttendanceCorrection, listLeaveTypes, listLeaveRequests, listLeaveBalances, createLeaveType, updateLeaveType, createLeaveRequest, transitionLeaveRequest, login, logout, performTaskAction, removeTaskDependency, removeTaskChecklistItem, removeTaskTemplate, resendInvitation, restoreSession, saveSession, updateHelpdeskTicket, updateProjectMilestone, updateTaskChecklistItem, updateTaskTemplate } from './api.js'

const jsonResponse = (data, status = 200) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => data,
})

beforeEach(() => {
  clearSession()
  sessionStorage.clear()
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => vi.unstubAllGlobals())

describe('WorkSphere API client', () => {
  it('ends a stalled employee account request with a clear timeout error', async () => {
    vi.useFakeTimers()
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-create' })).mockImplementationOnce((url, options) => new Promise((resolve, reject) => {
      options.signal.addEventListener('abort', () => reject(new Error('request aborted')), { once: true })
    }))
    const pending = createEmployee('cookie-session', 'org-1', { email: 'new@example.com' }).catch(error => error)
    try {
      await vi.advanceTimersByTimeAsync(0)
      await vi.advanceTimersByTimeAsync(30000)
      await expect(pending).resolves.toMatchObject({ message: expect.stringContaining('server took too long') })
    } finally {
      vi.useRealTimers()
    }
  })

  it('lists organization shift patterns and assignments and applies configured schedule data', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, results: [{ id: 'shift-1', name: 'Early shift' }] }))
    await expect(listShiftPatterns('cookie-session', 'org-1')).resolves.toMatchObject([{ name: 'Early shift' }])
    fetch.mockResolvedValueOnce(jsonResponse({ count: 0, results: [] }))
    await expect(listShiftAssignments('cookie-session', 'org-1')).resolves.toEqual([])
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-shift' })).mockResolvedValueOnce(jsonResponse({ id: 'shift-1', name: 'Early shift' }, 201))
    await expect(createShiftPattern('cookie-session', 'org-1', { name: 'Early shift', workdays: [0, 1, 2, 3, 4] })).resolves.toMatchObject({ name: 'Early shift' })
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'assignment-1', employee_code: 'E-1', shift_name: 'Early shift' }, 201))
    await expect(createShiftAssignment('cookie-session', 'org-1', { employee_id: 'emp-1', shift_pattern_id: 'shift-1', effective_from: '2026-12-23' })).resolves.toMatchObject({ employee_code: 'E-1' })
  })

  it('loads the organization-local monthly attendance summary', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ month: '2026-12', count: 1, results: [{ employee_code: 'E-1', record_count: 2, total_seconds: 3600 }] }))
    await expect(listAttendanceMonthlySummary('cookie-session', 'org-1', '2026-12')).resolves.toMatchObject({ month: '2026-12', results: [{ total_seconds: 3600 }] })
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/org-1/attendance/monthly-summary/?month=2026-12', expect.objectContaining({ credentials: 'include' }))
  })

  it('lists, requests and reviews attendance corrections through scoped endpoints', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, results: [{ id: 'correction-1', status: 'PENDING' }] }))
    await expect(listAttendanceCorrections('cookie-session', 'org-1')).resolves.toMatchObject([{ id: 'correction-1' }])
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-correction' })).mockResolvedValueOnce(jsonResponse({ id: 'correction-1', status: 'PENDING' }, 201))
    const values = { attendance_record_id: 'record-1', requested_started_at: '2026-12-22T08:45:00Z', requested_ended_at: '2026-12-22T16:55:00Z', reason: 'Forgot to clock in' }
    await expect(createAttendanceCorrection('cookie-session', 'org-1', values)).resolves.toMatchObject({ status: 'PENDING' })
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'correction-1', status: 'APPROVED' }))
    await expect(transitionAttendanceCorrection('cookie-session', 'org-1', 'correction-1', 'approve')).resolves.toMatchObject({ status: 'APPROVED' })
    expect(fetch).toHaveBeenLastCalledWith('/api/v1/organizations/org-1/attendance-corrections/correction-1/approve/', expect.objectContaining({ method: 'POST' }))
  })

  it('loads configured leave types, requests and balances and sends leave workflow changes', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, results: [{ id: 'leave-type-1', name: 'Personal leave' }] }))
    await expect(listLeaveTypes('cookie-session', 'org-1')).resolves.toMatchObject([{ name: 'Personal leave' }])
    fetch.mockResolvedValueOnce(jsonResponse({ count: 0, results: [] }))
    await expect(listLeaveRequests('cookie-session', 'org-1')).resolves.toEqual([])
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, results: [{ leave_type_name: 'Personal leave', remaining_days: '18.00' }] }))
    await expect(listLeaveBalances('cookie-session', 'org-1')).resolves.toMatchObject([{ remaining_days: '18.00' }])
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-leave' })).mockResolvedValueOnce(jsonResponse({ id: 'leave-type-1', name: 'Personal leave' }, 201))
    await expect(createLeaveType('cookie-session', 'org-1', { name: 'Personal leave', annual_allowance_days: '20' })).resolves.toMatchObject({ id: 'leave-type-1' })
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'leave-type-1', name: 'Personal leave', annual_allowance_days: '24' }))
    await expect(updateLeaveType('cookie-session', 'org-1', 'leave-type-1', { annual_allowance_days: '24' })).resolves.toMatchObject({ annual_allowance_days: '24' })
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'leave-1', status: 'PENDING' }, 201))
    await expect(createLeaveRequest('cookie-session', 'org-1', { leave_type_id: 'leave-type-1', start_date: '2026-12-30', end_date: '2026-12-31', reason: 'Appointment' })).resolves.toMatchObject({ status: 'PENDING' })
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'leave-1', status: 'APPROVED' }))
    await expect(transitionLeaveRequest('cookie-session', 'org-1', 'leave-1', 'approve')).resolves.toMatchObject({ status: 'APPROVED' })
    expect(fetch).toHaveBeenLastCalledWith('/api/v1/organizations/org-1/leave-requests/leave-1/approve/', expect.objectContaining({ method: 'POST' }))
  })

  it('creates, corrects, submits and reviews timesheets through organization-scoped APIs', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, results: [{ id: 'sheet-1', status: 'DRAFT' }] }))
    await expect(listTimesheets('cookie-session', 'org-1')).resolves.toEqual([{ id: 'sheet-1', status: 'DRAFT' }])
    const values = { period_start: '2026-12-21', period_end: '2026-12-27', entries: [{ work_date: '2026-12-22', project_id: 'project-1', description: 'Design', duration_minutes: 90, billable: true }] }
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-timesheet' })).mockResolvedValueOnce(jsonResponse({ id: 'sheet-1', status: 'DRAFT' }, 201))
    await expect(createTimesheet('cookie-session', 'org-1', values)).resolves.toMatchObject({ status: 'DRAFT' })
    expect(fetch).toHaveBeenLastCalledWith('/api/v1/organizations/org-1/timesheets/', expect.objectContaining({ method: 'POST', body: JSON.stringify(values) }))
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'sheet-1', status: 'DRAFT' }))
    await expect(updateTimesheet('cookie-session', 'org-1', 'sheet-1', values)).resolves.toMatchObject({ id: 'sheet-1' })
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'sheet-1', status: 'SUBMITTED' }))
    await expect(transitionTimesheet('cookie-session', 'org-1', 'sheet-1', 'submit')).resolves.toMatchObject({ status: 'SUBMITTED' })
    expect(fetch).toHaveBeenLastCalledWith('/api/v1/organizations/org-1/timesheets/sheet-1/submit/', expect.objectContaining({ method: 'POST' }))
  })
  it('loads, sends, cancels and accepts organization invitations through cookie and CSRF APIs', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, next: null, results: [{ id: 'invite-1', email: 'new@example.test' }] }))
    await expect(listInvitations('cookie-session', 'org-1')).resolves.toEqual([{ id: 'invite-1', email: 'new@example.test' }])
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-invite' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'invite-1', status: 'PENDING' }, 201))
    await expect(createInvitation('cookie-session', 'org-1', { email: 'new@example.test', role: 'EMPLOYEE', team_id: 'team-1' })).resolves.toMatchObject({ status: 'PENDING' })
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/invitations/', expect.objectContaining({
      method: 'POST', credentials: 'include', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-invite' }),
    }))
    fetch.mockResolvedValueOnce(jsonResponse(null, 204))
    await expect(cancelInvitation('cookie-session', 'org-1', 'invite-1')).resolves.toBeNull()
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'invite-1', status: 'PENDING', send_count: 2 }))
    await expect(resendInvitation('cookie-session', 'org-1', 'invite-1')).resolves.toMatchObject({ send_count: 2 })
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/org-1/invitations/invite-1/resend/', expect.objectContaining({ method: 'POST', credentials: 'include' }))
    fetch.mockResolvedValueOnce(jsonResponse({ detail: 'Invitation accepted.' }, 201))
    await expect(acceptInvitation('invite-token', 'Invitee-passphrase-84!')).resolves.toMatchObject({ detail: 'Invitation accepted.' })
    expect(fetch).toHaveBeenLastCalledWith('/api/v1/invitations/accept/', expect.objectContaining({
      method: 'POST', credentials: 'include', body: JSON.stringify({ token: 'invite-token', password: 'Invitee-passphrase-84!' }),
    }))
  })

  it('builds the organization-scoped manual timesheet CSV download URL', () => {
    expect(timesheetExportUrl('org-1')).toBe('/api/v1/organizations/org-1/timesheets/export.csv')
  })

  it('builds the scoped aggregate task report CSV download URL', () => {
    expect(analyticsReportExportUrl('org-1', 7)).toBe('/api/v1/organizations/org-1/analytics/summary/export.csv?period_days=7')
  })

  it('lists announcements and publishes them through cookie and CSRF APIs', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, next: null, results: [{ id: 'notice-1', title: 'Team update' }] }))
    await expect(listAnnouncements('access-1', 'org-1')).resolves.toEqual([{ id: 'notice-1', title: 'Team update' }])
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/v1/organizations/org-1/announcements/', expect.objectContaining({ credentials: 'include' }))

    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-announcement' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'notice-1', title: 'Team update' }, 201))
    await expect(createAnnouncement('access-1', 'org-1', { title: 'Team update', body: 'Planning starts Monday.' })).resolves.toMatchObject({ title: 'Team update' })
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/announcements/', expect.objectContaining({ method: 'POST', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-announcement' }) }))
  })

  it('lists assets and registers an assigned asset through cookie and CSRF APIs', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, next: null, results: [{ id: 'asset-1', asset_code: 'LAP-01' }] }))
    await expect(listAssets('access-1', 'org-1')).resolves.toEqual([{ id: 'asset-1', asset_code: 'LAP-01' }])
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/v1/organizations/org-1/assets/', expect.objectContaining({ credentials: 'include' }))

    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-asset' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'asset-1', asset_code: 'LAP-01', status: 'ASSIGNED' }, 201))
    await expect(createAsset('access-1', 'org-1', { asset_code: 'LAP-01', name: 'Work laptop' })).resolves.toMatchObject({ status: 'ASSIGNED' })
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/assets/', expect.objectContaining({ method: 'POST', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-asset' }) }))
  })

  it('uploads and privately downloads an employee PDF with cookie and CSRF protection', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, next: null, results: [{ id: 'doc-1', title: 'My certificate' }] }))
    await expect(listEmployeeDocuments('access-1', 'org-1')).resolves.toEqual([{ id: 'doc-1', title: 'My certificate' }])
    const upload = new FormData()
    upload.append('title', 'My certificate')
    upload.append('category', 'CERTIFICATION')
    upload.append('file', new File(['%PDF-1.7'], 'certificate.pdf', { type: 'application/pdf' }))
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-document' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'doc-1', title: 'My certificate' }, 201))
    await expect(uploadEmployeeDocument('access-1', 'org-1', upload)).resolves.toMatchObject({ id: 'doc-1' })
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/employee-documents/', expect.objectContaining({ method: 'POST', body: upload, credentials: 'include' }))
    expect(fetch.mock.calls[2][1].headers).not.toHaveProperty('Content-Type')

    fetch.mockResolvedValueOnce({ ok: true, status: 200, blob: async () => new Blob(['%PDF-1.7'], { type: 'application/pdf' }) })
    await expect(downloadEmployeeDocument('access-1', 'org-1', 'doc-1')).resolves.toBeInstanceOf(Blob)
    fetch.mockResolvedValueOnce({ ok: true, status: 204, json: async () => null })
    await expect(deleteEmployeeDocument('access-1', 'org-1', 'doc-1')).resolves.toBeNull()
  })

  it('gets a CSRF token then logs in without receiving JWTs in JavaScript', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-1' }))
      .mockResolvedValueOnce(jsonResponse({ detail: 'Signed in.' }))
    await expect(login('person@example.com', 'long-password')).resolves.toEqual({ access: 'cookie-session' })
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/v1/auth/csrf/', expect.objectContaining({ credentials: 'include' }))
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/auth/token/', expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ email: 'person@example.com', password: 'long-password' }),
      credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-1' }),
    }))
    expect(sessionStorage.getItem('worksphere.session')).toBeNull()
  })

  it('restores the browser session by asking the cookie-authenticated session endpoint', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-2' }))
      .mockResolvedValueOnce(jsonResponse({ authenticated: true }))

    await expect(restoreSession()).resolves.toEqual({ access: 'cookie-session' })
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/auth/session/', expect.objectContaining({ credentials: 'include' }))
    expect(getSession()).toEqual({ access: 'cookie-session' })
  })

  it('loads the signed-in users organization memberships', async () => {
    fetch.mockResolvedValue(jsonResponse({ results: [{ id: 'org-1', name: 'Northstar' }] }))
    await expect(listOrganizations('access-1')).resolves.toEqual([{ id: 'org-1', name: 'Northstar' }])
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/', expect.objectContaining({
      credentials: 'include', headers: expect.not.objectContaining({ Authorization: expect.anything() }),
    }))
  })

  it('posts assigned employee transitions to the task API', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-task' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'task-1', status: 'ACCEPTED' }))
    await expect(performTaskAction('access-1', 'org-1', 'task-1', 'accept')).resolves.toMatchObject({ status: 'ACCEPTED' })
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/tasks/task-1/accept/', expect.objectContaining({
      method: 'POST',
      credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-task' }),
    }))
  })

  it('follows pagination links so workspace lists and metrics use all API records', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ count: 2, next: 'http://localhost/api/v1/organizations/org-1/tasks/?page=2', results: [{ id: 'task-1' }] }))
      .mockResolvedValueOnce(jsonResponse({ count: 2, next: null, results: [{ id: 'task-2' }] }))
    await expect(listTasks('access-1', 'org-1')).resolves.toEqual([{ id: 'task-1' }, { id: 'task-2' }])
    expect(fetch).toHaveBeenNthCalledWith(2, 'http://localhost/api/v1/organizations/org-1/tasks/?page=2', expect.any(Object))
  })

  it('lists projects from the organization project API', async () => {
    fetch.mockResolvedValue(jsonResponse({ count: 1, next: null, results: [{ id: 'project-1', name: 'Onboarding' }] }))
    await expect(listProjects('access-1', 'org-1')).resolves.toEqual([{ id: 'project-1', name: 'Onboarding' }])
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/org-1/projects/', expect.objectContaining({ credentials: 'include' }))
  })

  it('creates a project with browser CSRF protection', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-project' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'project-1', name: 'Onboarding' }, 201))
    await expect(createProject('access-1', 'org-1', { name: 'Onboarding', team_id: 'team-1' })).resolves.toMatchObject({ id: 'project-1' })
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/projects/', expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ name: 'Onboarding', team_id: 'team-1' }),
      credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-project' }),
    }))
  })

  it('loads task templates from the organization-scoped API', async () => {
    fetch.mockResolvedValue(jsonResponse({ count: 1, next: null, results: [{ id: 'template-1', name: 'Release' }] }))
    await expect(listTaskTemplates('access-1', 'org-1')).resolves.toEqual([{ id: 'template-1', name: 'Release' }])
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/org-1/task-templates/', expect.objectContaining({ credentials: 'include' }))
  })

  it('creates task templates with the browser CSRF header', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-template' })).mockResolvedValueOnce(jsonResponse({ id: 'template-1' }, 201))
    const values = { name: 'Release', team_id: 'team-1', title: 'Prepare release', checklist_titles: ['Run tests'] }
    await expect(createTaskTemplate('access-1', 'org-1', values)).resolves.toMatchObject({ id: 'template-1' })
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/task-templates/', expect.objectContaining({
      method: 'POST', body: JSON.stringify(values), credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-template' }),
    }))
  })

  it('updates and deletes templates through scoped CSRF-protected routes', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-template-edit' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'template-1', name: 'Release runbook' }))
      .mockResolvedValueOnce({ ok: true, status: 204, json: async () => null })
    await expect(updateTaskTemplate('access-1', 'org-1', 'template-1', { name: 'Release runbook' })).resolves.toMatchObject({ name: 'Release runbook' })
    await expect(removeTaskTemplate('access-1', 'org-1', 'template-1')).resolves.toBeNull()
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/task-templates/template-1/', expect.objectContaining({ method: 'PATCH' }))
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/task-templates/template-1/', expect.objectContaining({ method: 'DELETE' }))
  })

  it('loads visible attendance and records manual clock in/out with CSRF', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, next: null, results: [{ id: 'attendance-1', employee_code: 'E-1' }] }))
    await expect(listAttendance('access-1', 'org-1')).resolves.toEqual([{ id: 'attendance-1', employee_code: 'E-1' }])
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/v1/organizations/org-1/attendance/', expect.objectContaining({ credentials: 'include' }))

    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-attendance' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'attendance-1', ended_at: null }, 201))
      .mockResolvedValueOnce(jsonResponse({ id: 'attendance-1', ended_at: '2026-12-23T12:30:00Z' }))
    await expect(clockIn('access-1', 'org-1')).resolves.toMatchObject({ ended_at: null })
    await expect(clockOut('access-1', 'org-1')).resolves.toMatchObject({ ended_at: expect.any(String) })
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/attendance/clock-in/', expect.objectContaining({ method: 'POST', credentials: 'include' }))
    expect(fetch).toHaveBeenNthCalledWith(4, '/api/v1/organizations/org-1/attendance/clock-out/', expect.objectContaining({ method: 'POST', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-attendance' }) }))
  })

  it('lists, creates and updates private helpdesk tickets through cookie and CSRF APIs', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, next: null, results: [{ id: 'ticket-1', subject: 'Login issue' }] }))
    await expect(listHelpdeskTickets('access-1', 'org-1')).resolves.toEqual([{ id: 'ticket-1', subject: 'Login issue' }])
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/v1/organizations/org-1/helpdesk/tickets/', expect.objectContaining({ credentials: 'include' }))

    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-helpdesk' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'ticket-1', status: 'OPEN' }, 201))
    await expect(createHelpdeskTicket('access-1', 'org-1', { subject: 'Login issue', description: 'Sign in fails.' })).resolves.toMatchObject({ status: 'OPEN' })
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'ticket-1', status: 'IN_PROGRESS' }))
    await expect(updateHelpdeskTicket('access-1', 'org-1', 'ticket-1', { status: 'IN_PROGRESS' })).resolves.toMatchObject({ status: 'IN_PROGRESS' })
    fetch.mockResolvedValueOnce(jsonResponse({ id: 'message-1', body: 'We are checking.' }, 201))
    await expect(createHelpdeskTicketMessage('access-1', 'org-1', 'ticket-1', 'We are checking.')).resolves.toMatchObject({ body: 'We are checking.' })
  })

  it('reads and saves organization helpdesk SLA targets through cookie and CSRF APIs', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ first_response_hours: 4, resolution_hours: 24 }))
    await expect(getHelpdeskSlaPolicy('access-1', 'org-1')).resolves.toEqual({ first_response_hours: 4, resolution_hours: 24 })
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-helpdesk-sla' }))
      .mockResolvedValueOnce(jsonResponse({ first_response_hours: 6, resolution_hours: 36 }))
    await expect(updateHelpdeskSlaPolicy('access-1', 'org-1', { first_response_hours: 6, resolution_hours: 36 })).resolves.toMatchObject({ first_response_hours: 6 })
    expect(fetch).toHaveBeenLastCalledWith('/api/v1/organizations/org-1/helpdesk/sla/', expect.objectContaining({ method: 'PUT', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-helpdesk-sla' }) }))
  })

  it('lists team calendar events and creates events with CSRF protection', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ count: 1, next: null, results: [{ id: 'event-1', title: 'Planning' }] }))
    await expect(listCalendarEvents('access-1', 'org-1')).resolves.toEqual([{ id: 'event-1', title: 'Planning' }])
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/v1/organizations/org-1/calendar/events/', expect.objectContaining({ credentials: 'include' }))
    fetch.mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-calendar' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'event-1', title: 'Planning' }, 201))
    const values = { team_id: 'team-1', title: 'Planning', starts_at: '2027-01-15T10:00:00.000Z', ends_at: '2027-01-15T11:00:00.000Z' }
    await expect(createCalendarEvent('access-1', 'org-1', values)).resolves.toMatchObject({ title: 'Planning' })
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/calendar/events/', expect.objectContaining({ method: 'POST', body: JSON.stringify(values), headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-calendar' }) }))
  })

  it('creates a project milestone through the nested CSRF-protected endpoint', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-milestone' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'milestone-1', title: 'Design approved' }, 201))
    const values = { title: 'Design approved', status: 'IN_PROGRESS', due_date: '2027-01-15' }

    await expect(createProjectMilestone('access-1', 'org-1', 'project-1', values)).resolves.toMatchObject({ id: 'milestone-1' })
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/projects/project-1/milestones/', expect.objectContaining({
      method: 'POST', body: JSON.stringify(values), credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-milestone' }),
    }))
  })

  it('updates a milestone status through the scoped project endpoint', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-milestone-update' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'milestone-1', title: 'Design approved', status: 'COMPLETED' }))
    await expect(updateProjectMilestone('access-1', 'org-1', 'project-1', 'milestone-1', { status: 'COMPLETED' }))
      .resolves.toMatchObject({ status: 'COMPLETED' })
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/projects/project-1/milestones/milestone-1/', expect.objectContaining({
      method: 'PATCH', body: JSON.stringify({ status: 'COMPLETED' }), credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-milestone-update' }),
    }))
  })

  it('adds and removes task dependencies through CSRF-protected scoped routes', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-dependency' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'dependency-1', depends_on_id: 'task-2' }, 201))
      .mockResolvedValueOnce(jsonResponse(null, 204))
    await expect(addTaskDependency('access-1', 'org-1', 'task-1', 'task-2')).resolves.toMatchObject({ id: 'dependency-1' })
    await removeTaskDependency('access-1', 'org-1', 'task-1', 'dependency-1')
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/tasks/task-1/dependencies/', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ depends_on_id: 'task-2' }), credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-dependency' }),
    }))
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/tasks/task-1/dependencies/dependency-1/', expect.objectContaining({
      method: 'DELETE', credentials: 'include', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-dependency' }),
    }))
  })

  it('creates, updates and removes task checklist items through scoped CSRF-protected routes', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-checklist' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'item-1', title: 'Run tests', is_completed: false }, 201))
      .mockResolvedValueOnce(jsonResponse({ id: 'item-1', title: 'Run tests', is_completed: true }))
      .mockResolvedValueOnce(jsonResponse(null, 204))
    await createTaskChecklistItem('access-1', 'org-1', 'task-1', 'Run tests')
    await updateTaskChecklistItem('access-1', 'org-1', 'task-1', 'item-1', true)
    await removeTaskChecklistItem('access-1', 'org-1', 'task-1', 'item-1')
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/tasks/task-1/checklist/', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ title: 'Run tests' }), credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-checklist' }),
    }))
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/tasks/task-1/checklist/item-1/', expect.objectContaining({
      method: 'PATCH', body: JSON.stringify({ is_completed: true }), credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-checklist' }),
    }))
    expect(fetch).toHaveBeenNthCalledWith(4, '/api/v1/organizations/org-1/tasks/task-1/checklist/item-1/', expect.objectContaining({
      method: 'DELETE', credentials: 'include', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-checklist' }),
    }))
  })

  it('adds an existing verified account as an employee organization member', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-member' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'membership-1', user_id: 'user-1', role: 'EMPLOYEE', is_active: true }))
    await createMembership('access-1', 'org-1', 'person@example.com')
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/memberships/', expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ email: 'person@example.com', role: 'EMPLOYEE', is_active: true }),
      credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-member' }),
    }))
  })

  it('loads the tenant analytics summary from the real API', async () => {
    fetch.mockResolvedValue(jsonResponse({ people_count: 4, total_tasks: 9 }))
    await expect(getAnalyticsSummary('access-1', 'org-1', 7)).resolves.toMatchObject({ people_count: 4 })
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/org-1/analytics/summary/?period_days=7', expect.objectContaining({
      credentials: 'include', headers: expect.not.objectContaining({ Authorization: expect.anything() }),
    }))
  })

  it('applies custom report dates and organization filters to summary and CSV/Excel/PDF URLs', async () => {
    const filters = {
      start_date: '2026-12-01', end_date: '2026-12-31', department_id: 'dept-1',
      team_id: 'team-1', employee_id: 'employee-1', project_id: 'project-1', task_status: 'APPROVED',
    }
    const expectedUrl = '/api/v1/organizations/org-1/analytics/summary/?start_date=2026-12-01&end_date=2026-12-31&department_id=dept-1&team_id=team-1&employee_id=employee-1&project_id=project-1&task_status=APPROVED'
    fetch.mockResolvedValue(jsonResponse({ total_tasks: 2 }))

    await expect(getAnalyticsSummary('access-1', 'org-1', 30, filters)).resolves.toMatchObject({ total_tasks: 2 })

    expect(fetch).toHaveBeenCalledWith(expectedUrl, expect.objectContaining({ credentials: 'include' }))
    expect(analyticsReportExportUrl('org-1', 30, filters)).toBe(expectedUrl.replace('/summary/', '/summary/export.csv'))
    expect(analyticsReportExportUrl('org-1', 30, filters, 'xlsx')).toBe(expectedUrl.replace('/summary/', '/summary/export.xlsx'))
    expect(analyticsReportExportUrl('org-1', 30, filters, 'pdf')).toBe(expectedUrl.replace('/summary/', '/summary/export.pdf'))
  })

  it('loads department filter options from the active organization API', async () => {
    fetch.mockResolvedValueOnce(jsonResponse({ results: [{ id: 'dept-1', name: 'Operations' }] }))
    await expect(listDepartments('access-1', 'org-1')).resolves.toEqual([{ id: 'dept-1', name: 'Operations' }])
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/org-1/departments/', expect.objectContaining({ credentials: 'include' }))
  })

  it('loads and marks only organization notification records through the API', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ unread_count: 1, results: [{ id: 'notice-1' }] }))
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-notice' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'notice-1', read_at: '2026-12-22T10:00:00Z' }))
    const inbox = await listNotifications('access-1', 'org-1')
    const read = await markNotificationRead('access-1', 'org-1', 'notice-1')

    expect(inbox.unread_count).toBe(1)
    expect(read.read_at).toBeTruthy()
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/v1/organizations/org-1/notifications/', expect.objectContaining({
      credentials: 'include', headers: expect.not.objectContaining({ Authorization: expect.anything() }),
    }))
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/v1/organizations/org-1/notifications/notice-1/read/', expect.objectContaining({
      method: 'POST', credentials: 'include', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-notice' }),
    }))
  })

  it('opens the tenant inbox stream with the access token outside the URL', () => {
    const sockets = []
    vi.stubGlobal('WebSocket', class {
      constructor(url, protocols) { this.url = url; this.protocols = protocols; sockets.push(this) }
    })

    const socket = openNotificationSocket('access.jwt-token', 'org-1')

    expect(socket.url).toBe('ws://localhost:3000/ws/organizations/org-1/notifications/')
    expect(socket.protocols).toEqual(['worksphere.notifications.v1'])
    expect(sockets).toContain(socket)
  })

  it('refreshes an expired access token once and retries the request', async () => {
    saveSession({ access: 'expired-access', refresh: 'refresh-1', email: 'person@example.com' })
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-3' }))
      .mockResolvedValueOnce(jsonResponse({ authenticated: true }))
      .mockResolvedValueOnce(jsonResponse({ detail: 'token_not_valid' }, 401))
      .mockResolvedValueOnce(jsonResponse({ detail: 'Session refreshed.' }))
      .mockResolvedValueOnce(jsonResponse({ results: [{ id: 'org-1' }] }))

    await restoreSession()
    await expect(listOrganizations('cookie-session')).resolves.toEqual([{ id: 'org-1' }])
    expect(fetch).toHaveBeenNthCalledWith(4, '/api/v1/auth/token/refresh/', expect.objectContaining({
      method: 'POST', credentials: 'include', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-3' }),
    }))
    expect(fetch).toHaveBeenNthCalledWith(5, '/api/v1/organizations/', expect.objectContaining({
      credentials: 'include', headers: expect.not.objectContaining({ Authorization: expect.anything() }),
    }))
    expect(sessionStorage.getItem('worksphere.session')).toBeNull()
  })

  it('logs out through the cookie endpoint and clears the in-memory session', async () => {
    saveSession({ access: 'a1', refresh: 'r1' })
    fetch
      .mockResolvedValueOnce(jsonResponse({ csrfToken: 'csrf-4' }))
      .mockResolvedValueOnce({ ok: true, status: 204, json: async () => null })
    await logout()

    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/auth/logout/', expect.objectContaining({
      method: 'POST', credentials: 'include', headers: expect.objectContaining({ 'X-CSRFToken': 'csrf-4' }),
    }))
    expect(getSession()).toBeNull()
    expect(sessionStorage.getItem('worksphere.session')).toBeNull()
  })
})
