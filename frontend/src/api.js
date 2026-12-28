const API_ROOT = import.meta.env.VITE_API_BASE_URL || '/api/v1'
const SESSION_KEY = 'worksphere.session'
const COOKIE_SESSION = 'cookie-session'
const REQUEST_TIMEOUT_MS = 30000
let sessionMemory = null
let csrfToken = null

async function fetchWithTimeout(url, options = {}) {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
  try {
    return await fetch(url, { ...options, signal: controller.signal })
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error('The server took too long to respond. Please try again; if this keeps happening, contact your workspace admin.')
    }
    throw error
  } finally {
    clearTimeout(timeout)
  }
}

try {
  sessionStorage.removeItem(SESSION_KEY)
} catch {
  // Storage is not used for authentication; ignore browsers that disable it.
}

export function getSession() {
  return sessionMemory
}

export function saveSession() {
  sessionMemory = { access: COOKIE_SESSION }
}

export function clearSession() {
  sessionMemory = null
  csrfToken = null
  try {
    sessionStorage.removeItem(SESSION_KEY)
  } catch {
    return
  }
}

async function ensureCsrfToken() {
  if (csrfToken) return csrfToken
  const response = await fetchWithTimeout(`${API_ROOT}/auth/csrf/`, {
    headers: { Accept: 'application/json' },
    credentials: 'include',
  })
  if (!response.ok) throw new Error('Could not prepare a secure session. Try again shortly.')
  const data = await response.json()
  csrfToken = data.csrfToken
  if (!csrfToken) throw new Error('The service did not provide a CSRF token.')
  return csrfToken
}

export async function restoreSession() {
  try {
    await ensureCsrfToken()
    await request('/auth/session/', { token: COOKIE_SESSION })
    sessionMemory = { access: COOKIE_SESSION }
    return sessionMemory
  } catch {
    clearSession()
    return null
  }
}

function errorMessage(data, status) {
  const detail = data?.detail || data?.non_field_errors?.[0]
  if (typeof detail === 'string') {
    if (detail.toLowerCase().startsWith('no active account found with the given credentials')) return 'Email or password is incorrect.'
    return detail
  }
  if (data && typeof data === 'object') {
    for (const value of Object.values(data)) {
      if (Array.isArray(value) && value[0]) return String(value[0])
      if (typeof value === 'string') return value
    }
  }
  if (status === 401) return 'Your session has expired. Sign in again.'
  if (status >= 500) return 'The service could not complete this request. Try again shortly.'
  return 'The request could not be completed.'
}

async function request(path, { token, method = 'GET', body, retry = true } = {}) {
  const unsafe = !['GET', 'HEAD', 'OPTIONS', 'TRACE'].includes(method.toUpperCase())
  const needsCsrf = unsafe
  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData
  if (needsCsrf && !csrfToken) await ensureCsrfToken()
  const headers = { Accept: 'application/json' }
  if (body !== undefined && !isFormData) headers['Content-Type'] = 'application/json'
  if (needsCsrf && csrfToken) headers['X-CSRFToken'] = csrfToken
  let response
  try {
    response = await fetchWithTimeout(path.startsWith('http') ? path : `${API_ROOT}${path}`, {
      method,
      headers,
      credentials: 'include',
      ...(body === undefined ? {} : { body: isFormData ? body : JSON.stringify(body) }),
    })
  } catch (error) {
    if (error instanceof Error && error.message.startsWith('The server took too long')) throw error
    throw new Error('Could not reach WorkSphere. Check that the API is running and try again.')
  }
  if (response.status === 401 && token === COOKIE_SESSION && retry) {
    try {
      const refreshed = await fetchWithTimeout(`${API_ROOT}/auth/token/refresh/`, {
        method: 'POST',
        headers: { Accept: 'application/json', 'X-CSRFToken': csrfToken },
        credentials: 'include',
      })
      if (refreshed?.ok) {
        return request(path, { token: COOKIE_SESSION, method, body, retry: false })
      }
    } catch {
      clearSession()
    }
    clearSession()
  }
  let data = null
  try {
    data = await response.json()
  } catch {
    if (!response.ok) throw new Error(`Request failed (${response.status}).`)
  }
  if (!response.ok) throw new Error(errorMessage(data, response.status))
  return data
}

function results(data) {
  return Array.isArray(data) ? data : data?.results || []
}

async function allResults(path, token) {
  const items = []
  const visited = new Set()
  let next = path
  while (next && !visited.has(next)) {
    visited.add(next)
    const data = await request(next, { token })
    items.push(...results(data))
    next = data?.next || null
  }
  return items
}

export function login(email, password) {
  return ensureCsrfToken()
    .then(() => request('/auth/token/', { method: 'POST', body: { email, password } }))
    .then(() => {
      sessionMemory = { access: COOKIE_SESSION }
      return sessionMemory
    })
}

export async function listOrganizations(token) {
  return allResults('/organizations/', token)
}

export function createOrganization(token, name, timezone) {
  return request('/organizations/', { token, method: 'POST', body: { name, timezone } })
}

export function listEmployees(token, organizationId) {
  return allResults(`/organizations/${organizationId}/employees/`, token)
}

export function listDepartments(token, organizationId) {
  return allResults(`/organizations/${organizationId}/departments/`, token)
}

export function listTasks(token, organizationId) {
  return allResults(`/organizations/${organizationId}/tasks/`, token)
}

export function listTeams(token, organizationId) {
  return allResults(`/organizations/${organizationId}/teams/`, token)
}

export function listProjects(token, organizationId) {
  return allResults(`/organizations/${organizationId}/projects/`, token)
}

export function listAttendance(token, organizationId) {
  return allResults(`/organizations/${organizationId}/attendance/`, token)
}

export function clockIn(token, organizationId) {
  return request(`/organizations/${organizationId}/attendance/clock-in/`, { token, method: 'POST', body: {} })
}

export function clockOut(token, organizationId) {
  return request(`/organizations/${organizationId}/attendance/clock-out/`, { token, method: 'POST', body: {} })
}

export function listShiftPatterns(token, organizationId) {
  return allResults(`/organizations/${organizationId}/shift-patterns/`, token)
}

export function listShiftAssignments(token, organizationId) {
  return allResults(`/organizations/${organizationId}/shift-assignments/`, token)
}

export function createShiftPattern(token, organizationId, values) {
  return request(`/organizations/${organizationId}/shift-patterns/`, { token, method: 'POST', body: values })
}

export function createShiftAssignment(token, organizationId, values) {
  return request(`/organizations/${organizationId}/shift-assignments/`, { token, method: 'POST', body: values })
}

export function listAttendanceMonthlySummary(token, organizationId, month = new Date().toISOString().slice(0, 7)) {
  return request(`/organizations/${organizationId}/attendance/monthly-summary/?month=${encodeURIComponent(month)}`, { token })
}

export function listAttendanceCorrections(token, organizationId) {
  return allResults(`/organizations/${organizationId}/attendance-corrections/`, token)
}

export function createAttendanceCorrection(token, organizationId, values) {
  return request(`/organizations/${organizationId}/attendance-corrections/`, { token, method: 'POST', body: values })
}

export function transitionAttendanceCorrection(token, organizationId, id, action, comment = '') {
  return request(`/organizations/${organizationId}/attendance-corrections/${id}/${action}/`, { token, method: 'POST', body: { comment } })
}

export function listTimesheets(token, organizationId) {
  return allResults(`/organizations/${organizationId}/timesheets/`, token)
}

export function listLeaveTypes(token, organizationId) {
  return allResults(`/organizations/${organizationId}/leave-types/`, token)
}

export function listLeaveRequests(token, organizationId) {
  return allResults(`/organizations/${organizationId}/leave-requests/`, token)
}

export function listLeaveBalances(token, organizationId) {
  return allResults(`/organizations/${organizationId}/leave-balances/`, token)
}

export function createLeaveType(token, organizationId, values) {
  return request(`/organizations/${organizationId}/leave-types/`, { token, method: 'POST', body: values })
}

export function updateLeaveType(token, organizationId, leaveTypeId, values) {
  return request(`/organizations/${organizationId}/leave-types/${leaveTypeId}/`, { token, method: 'PATCH', body: values })
}

export function createLeaveRequest(token, organizationId, values) {
  return request(`/organizations/${organizationId}/leave-requests/`, { token, method: 'POST', body: values })
}

export function transitionLeaveRequest(token, organizationId, id, action, comment = '') {
  return request(`/organizations/${organizationId}/leave-requests/${id}/${action}/`, { token, method: 'POST', body: { comment } })
}

export function timesheetExportUrl(organizationId) {
  return `${API_ROOT}/organizations/${organizationId}/timesheets/export.csv`
}

export function createTimesheet(token, organizationId, values) {
  return request(`/organizations/${organizationId}/timesheets/`, { token, method: 'POST', body: values })
}

export function updateTimesheet(token, organizationId, timesheetId, values) {
  return request(`/organizations/${organizationId}/timesheets/${timesheetId}/`, { token, method: 'PATCH', body: values })
}

export function transitionTimesheet(token, organizationId, timesheetId, action, comment = '') {
  return request(`/organizations/${organizationId}/timesheets/${timesheetId}/${action}/`, { token, method: 'POST', body: { comment } })
}

export function listHelpdeskTickets(token, organizationId) {
  return allResults(`/organizations/${organizationId}/helpdesk/tickets/`, token)
}

export function getHelpdeskSlaPolicy(token, organizationId) {
  return request(`/organizations/${organizationId}/helpdesk/sla/`, { token })
}

export function updateHelpdeskSlaPolicy(token, organizationId, values) {
  return request(`/organizations/${organizationId}/helpdesk/sla/`, { token, method: 'PUT', body: values })
}

export function createHelpdeskTicket(token, organizationId, values) {
  return request(`/organizations/${organizationId}/helpdesk/tickets/`, { token, method: 'POST', body: values })
}

export function updateHelpdeskTicket(token, organizationId, ticketId, values) {
  return request(`/organizations/${organizationId}/helpdesk/tickets/${ticketId}/`, { token, method: 'PATCH', body: values })
}

export async function getPerformanceData(token, organizationId) {
  const [reviews, goals] = await Promise.all([
    allResults(`/organizations/${organizationId}/performance/reviews/`, token),
    allResults(`/organizations/${organizationId}/performance/goals/`, token),
  ])
  return { performance_reviews: reviews, performance_goals: goals }
}

export function createPerformanceReview(token, organizationId, values) {
  return request(`/organizations/${organizationId}/performance/reviews/`, { token, method: 'POST', body: values })
}

export function actOnPerformanceReview(token, organizationId, reviewId, action) {
  return request(`/organizations/${organizationId}/performance/reviews/${reviewId}/actions/`, { token, method: 'POST', body: { action } })
}

export function createPerformanceGoal(token, organizationId, values) {
  return request(`/organizations/${organizationId}/performance/goals/`, { token, method: 'POST', body: values })
}

export function updatePerformanceGoal(token, organizationId, goalId, values) {
  return request(`/organizations/${organizationId}/performance/goals/${goalId}/`, { token, method: 'PATCH', body: values })
}

export function listHelpdeskTicketMessages(token, organizationId, ticketId) {
  return allResults(`/organizations/${organizationId}/helpdesk/tickets/${ticketId}/messages/`, token)
}

export function createHelpdeskTicketMessage(token, organizationId, ticketId, body) {
  return request(`/organizations/${organizationId}/helpdesk/tickets/${ticketId}/messages/`, { token, method: 'POST', body: { body } })
}

export function uploadHelpdeskTicketAttachment(token, organizationId, ticketId, file) {
  const formData = new FormData()
  formData.append('file', file)
  return request(`/organizations/${organizationId}/helpdesk/tickets/${ticketId}/attachments/`, { token, method: 'POST', body: formData })
}

export async function downloadHelpdeskTicketAttachment(_token, organizationId, ticketId, attachmentId) {
  const response = await fetch(`${API_ROOT}/organizations/${organizationId}/helpdesk/tickets/${ticketId}/attachments/${attachmentId}/download/`, { credentials: 'include', headers: { Accept: 'application/octet-stream' } })
  if (!response.ok) {
    let data = {}
    try { data = await response.json() } catch { /* The server may return an empty error response. */ }
    throw new Error(errorMessage(data, response.status))
  }
  return response.blob()
}

export function listCalendarEvents(token, organizationId) {
  return allResults(`/organizations/${organizationId}/calendar/events/`, token)
}

export function createCalendarFeed(token, organizationId) {
  return request(`/organizations/${organizationId}/calendar/feed-token/`, { token, method: 'POST' })
}

export function revokeCalendarFeed(token, organizationId) {
  return request(`/organizations/${organizationId}/calendar/feed-token/`, { token, method: 'DELETE' })
}

export function getGoogleCalendarConnection(token, organizationId) {
  return request(`/organizations/${organizationId}/calendar/google/connection/`, { token })
}

export function startGoogleCalendarConnection(token, organizationId) {
  return request(`/organizations/${organizationId}/calendar/google/connection/`, { token, method: 'POST' })
}

export function syncGoogleCalendar(token, organizationId) {
  return request(`/organizations/${organizationId}/calendar/google/sync/`, { token, method: 'POST', body: {} })
}

export function disconnectGoogleCalendar(token, organizationId) {
  return request(`/organizations/${organizationId}/calendar/google/connection/`, { token, method: 'DELETE' })
}

export function createCalendarEvent(token, organizationId, values) {
  return request(`/organizations/${organizationId}/calendar/events/`, { token, method: 'POST', body: values })
}

export function listAnnouncements(token, organizationId) {
  return allResults(`/organizations/${organizationId}/announcements/`, token)
}

export function createAnnouncement(token, organizationId, values) {
  return request(`/organizations/${organizationId}/announcements/`, { token, method: 'POST', body: values })
}

export function listAssets(token, organizationId) {
  return allResults(`/organizations/${organizationId}/assets/`, token)
}

export function createAsset(token, organizationId, values) {
  return request(`/organizations/${organizationId}/assets/`, { token, method: 'POST', body: values })
}

export function listEmployeeDocuments(token, organizationId) {
  return allResults(`/organizations/${organizationId}/employee-documents/`, token)
}

export function getEmployeeDocumentRetentionPolicy(token, organizationId) {
  return request(`/organizations/${organizationId}/employee-documents/retention-policy/`, { token })
}

export function updateEmployeeDocumentRetentionPolicy(token, organizationId, retentionDays) {
  return request(`/organizations/${organizationId}/employee-documents/retention-policy/`, {
    token, method: 'PUT', body: { retention_days: Number(retentionDays) },
  })
}

export function disableEmployeeDocumentRetentionPolicy(token, organizationId) {
  return request(`/organizations/${organizationId}/employee-documents/retention-policy/`, { token, method: 'DELETE' })
}

export function uploadEmployeeDocument(token, organizationId, formData) {
  return request(`/organizations/${organizationId}/employee-documents/`, { token, method: 'POST', body: formData })
}

export async function downloadEmployeeDocument(_token, organizationId, documentId) {
  const response = await fetch(`${API_ROOT}/organizations/${organizationId}/employee-documents/${documentId}/download/`, {
    credentials: 'include', headers: { Accept: 'application/pdf' },
  })
  if (!response.ok) {
    let data = {}
    try { data = await response.json() } catch { /* The server may return an empty error response. */ }
    throw new Error(errorMessage(data, response.status))
  }
  return response.blob()
}

export function deleteEmployeeDocument(token, organizationId, documentId) {
  return request(`/organizations/${organizationId}/employee-documents/${documentId}/`, { token, method: 'DELETE' })
}

export function listTaskTemplates(token, organizationId) {
  return allResults(`/organizations/${organizationId}/task-templates/`, token)
}

export function createTaskTemplate(token, organizationId, values) {
  return request(`/organizations/${organizationId}/task-templates/`, { token, method: 'POST', body: values })
}

export function updateTaskTemplate(token, organizationId, templateId, values) {
  return request(`/organizations/${organizationId}/task-templates/${templateId}/`, { token, method: 'PATCH', body: values })
}

export function removeTaskTemplate(token, organizationId, templateId) {
  return request(`/organizations/${organizationId}/task-templates/${templateId}/`, { token, method: 'DELETE' })
}

export function createProject(token, organizationId, values) {
  return request(`/organizations/${organizationId}/projects/`, { token, method: 'POST', body: values })
}

export function createProjectMilestone(token, organizationId, projectId, values) {
  return request(`/organizations/${organizationId}/projects/${projectId}/milestones/`, { token, method: 'POST', body: values })
}

export function updateProjectMilestone(token, organizationId, projectId, milestoneId, values) {
  return request(`/organizations/${organizationId}/projects/${projectId}/milestones/${milestoneId}/`, {
    token, method: 'PATCH', body: values,
  })
}

export function listMemberships(token, organizationId) {
  return allResults(`/organizations/${organizationId}/memberships/`, token)
}

export function getAnalyticsSummary(token, organizationId, periodDays = 30, filters = {}) {
  return request(`/organizations/${organizationId}/analytics/summary/?${analyticsQuery(periodDays, filters)}`, { token })
}

function analyticsQuery(periodDays, filters = {}) {
  const params = new URLSearchParams()
  if (filters.start_date && filters.end_date) {
    params.set('start_date', filters.start_date)
    params.set('end_date', filters.end_date)
  } else {
    params.set('period_days', String(periodDays))
  }
  for (const key of ['department_id', 'team_id', 'employee_id', 'project_id', 'task_status']) {
    if (filters[key]) params.set(key, filters[key])
  }
  return params.toString()
}

export function analyticsReportExportUrl(organizationId, periodDays = 30, filters = {}, format = 'csv') {
  const extension = ['xlsx', 'pdf'].includes(format) ? format : 'csv'
  return `${API_ROOT}/organizations/${organizationId}/analytics/summary/export.${extension}?${analyticsQuery(periodDays, filters)}`
}

export function auditEventExportUrl(organizationId) {
  return `${API_ROOT}/organizations/${organizationId}/audit-events/export/`
}

export function listNotifications(token, organizationId) {
  return request(`/organizations/${organizationId}/notifications/`, { token })
}

export function markNotificationRead(token, organizationId, notificationId) {
  return request(`/organizations/${organizationId}/notifications/${notificationId}/read/`, { token, method: 'POST', body: {} })
}

export function listAutomationRules(token, organizationId) {
  return allResults(`/organizations/${organizationId}/automation/rules/`, token)
}

export function createAutomationRule(token, organizationId, values) {
  return request(`/organizations/${organizationId}/automation/rules/`, { token, method: 'POST', body: values })
}

export function updateAutomationRule(token, organizationId, ruleId, values) {
  return request(`/organizations/${organizationId}/automation/rules/${ruleId}/`, { token, method: 'PATCH', body: values })
}

export function removeAutomationRule(token, organizationId, ruleId) {
  return request(`/organizations/${organizationId}/automation/rules/${ruleId}/`, { token, method: 'DELETE' })
}

export function listAutomationExecutions(token, organizationId) {
  return allResults(`/organizations/${organizationId}/automation/executions/`, token)
}

export function retryAutomationExecution(token, organizationId, executionId) {
  return request(`/organizations/${organizationId}/automation/executions/${executionId}/retry/`, { token, method: 'POST', body: {} })
}

export function openNotificationSocket(token, organizationId) {
  if (typeof WebSocket === 'undefined') return null
  const apiUrl = new URL(API_ROOT, window.location.href)
  const socketUrl = new URL(`/ws/organizations/${organizationId}/notifications/`, apiUrl.origin)
  socketUrl.protocol = apiUrl.protocol === 'https:' ? 'wss:' : 'ws:'
  return new WebSocket(socketUrl.toString(), ['worksphere.notifications.v1'])
}

export function createMembership(token, organizationId, email) {
  return request(`/organizations/${organizationId}/memberships/`, {
    token, method: 'POST', body: { email, role: 'EMPLOYEE', is_active: true },
  })
}

export function listInvitations(token, organizationId) {
  return allResults(`/organizations/${organizationId}/invitations/`, token)
}

export function createInvitation(token, organizationId, values) {
  return request(`/organizations/${organizationId}/invitations/`, { token, method: 'POST', body: values })
}

export function cancelInvitation(token, organizationId, invitationId) {
  return request(`/organizations/${organizationId}/invitations/${invitationId}/`, { token, method: 'DELETE' })
}

export function resendInvitation(token, organizationId, invitationId) {
  return request(`/organizations/${organizationId}/invitations/${invitationId}/resend/`, { token, method: 'POST', body: {} })
}

export function acceptInvitation(token, password) {
  return request('/invitations/accept/', { method: 'POST', body: { token, ...(password ? { password } : {}) } })
}

export async function loadWorkspace(token, organizationId, includeTemplates = true, includePrivateDocuments = false, includeReportFilters = false, includeDocumentRetention = false, includeLifecycleChecklists = false) {
  const [employees, tasks, memberships, teams, projects, taskTemplates, attendance, attendanceCorrections, attendanceSummary, shiftPatterns, shiftAssignments, timesheets, leaveTypes, leaveRequests, leaveBalances, helpdeskTickets, helpdeskSlaPolicy, calendarEvents, announcements, assets, employeeDocuments, departments, invitations, documentRetentionPolicy, lifecycleChecklists, lifecycleTemplates] = await Promise.all([
    listEmployees(token, organizationId),
    listTasks(token, organizationId),
    listMemberships(token, organizationId),
    listTeams(token, organizationId),
    listProjects(token, organizationId),
    includeTemplates ? listTaskTemplates(token, organizationId) : Promise.resolve([]),
    listAttendance(token, organizationId),
    listAttendanceCorrections(token, organizationId),
    listAttendanceMonthlySummary(token, organizationId),
    listShiftPatterns(token, organizationId),
    listShiftAssignments(token, organizationId),
    listTimesheets(token, organizationId),
    listLeaveTypes(token, organizationId),
    listLeaveRequests(token, organizationId),
    listLeaveBalances(token, organizationId),
    listHelpdeskTickets(token, organizationId),
    getHelpdeskSlaPolicy(token, organizationId),
    listCalendarEvents(token, organizationId),
    listAnnouncements(token, organizationId),
    listAssets(token, organizationId),
    includePrivateDocuments ? listEmployeeDocuments(token, organizationId) : Promise.resolve([]),
    includeReportFilters ? listDepartments(token, organizationId) : Promise.resolve([]),
    includeReportFilters ? listInvitations(token, organizationId) : Promise.resolve([]),
    includeDocumentRetention ? getEmployeeDocumentRetentionPolicy(token, organizationId) : Promise.resolve(null),
    includeLifecycleChecklists ? listEmployeeLifecycleChecklists(token, organizationId) : Promise.resolve([]),
    includeLifecycleChecklists ? listEmployeeLifecycleChecklistTemplates(token, organizationId) : Promise.resolve([]),
  ])
  return {
    employees: results(employees), tasks: results(tasks), memberships: results(memberships),
    teams: results(teams), projects: results(projects), task_templates: results(taskTemplates), attendance: results(attendance), attendance_corrections: results(attendanceCorrections), attendance_summary: attendanceSummary, shift_patterns: results(shiftPatterns), shift_assignments: results(shiftAssignments), timesheets: results(timesheets), leave_types: results(leaveTypes), leave_requests: results(leaveRequests), leave_balances: results(leaveBalances),
    helpdesk_tickets: results(helpdeskTickets),
    helpdesk_sla_policy: helpdeskSlaPolicy,
    calendar_events: results(calendarEvents),
    announcements: results(announcements),
    assets: results(assets),
    employee_documents: results(employeeDocuments),
    employee_document_retention_policy: documentRetentionPolicy,
    employee_lifecycle_checklists: results(lifecycleChecklists),
    employee_lifecycle_checklist_templates: results(lifecycleTemplates),
    departments: results(departments),
    invitations: results(invitations),
  }
}

export function listEmployeeLifecycleChecklists(token, organizationId) {
  return request(`/organizations/${organizationId}/employee-lifecycle-checklists/`, { token })
}

export function listEmployeeLifecycleChecklistTemplates(token, organizationId) {
  return allResults(`/organizations/${organizationId}/employee-lifecycle-checklist-templates/`, token)
}

export function createEmployeeLifecycleChecklistTemplate(token, organizationId, values) {
  return request(`/organizations/${organizationId}/employee-lifecycle-checklist-templates/`, { token, method: 'POST', body: values })
}

export function createEmployeeLifecycleChecklist(token, organizationId, values) {
  return request(`/organizations/${organizationId}/employee-lifecycle-checklists/`, { token, method: 'POST', body: values })
}

export function offboardEmployee(token, organizationId, employeeId, checklistId) {
  return request(`/organizations/${organizationId}/employees/${employeeId}/offboard/`, {
    token, method: 'POST', body: { checklist_id: checklistId },
  })
}

export function updateEmployeeLifecycleChecklistItem(token, organizationId, checklistId, itemId, isComplete) {
  return request(`/organizations/${organizationId}/employee-lifecycle-checklists/${checklistId}/items/${itemId}/`, {
    token, method: 'PATCH', body: { is_complete: isComplete },
  })
}

export function createEmployee(token, organizationId, values) {
  return request(`/organizations/${organizationId}/employees/`, { token, method: 'POST', body: values })
}

export function resetEmployeePassword(token, organizationId, employeeId, password) {
  return request(`/organizations/${organizationId}/employees/${employeeId}/credentials/`, {
    token, method: 'POST', body: { password },
  })
}

export function createTask(token, organizationId, values) {
  return request(`/organizations/${organizationId}/tasks/`, { token, method: 'POST', body: values })
}

export function addTaskDependency(token, organizationId, taskId, dependsOnId) {
  return request(`/organizations/${organizationId}/tasks/${taskId}/dependencies/`, {
    token, method: 'POST', body: { depends_on_id: dependsOnId },
  })
}

export function removeTaskDependency(token, organizationId, taskId, dependencyId) {
  return request(`/organizations/${organizationId}/tasks/${taskId}/dependencies/${dependencyId}/`, {
    token, method: 'DELETE',
  })
}

export function createTaskChecklistItem(token, organizationId, taskId, title) {
  return request(`/organizations/${organizationId}/tasks/${taskId}/checklist/`, {
    token, method: 'POST', body: { title },
  })
}

export function updateTaskChecklistItem(token, organizationId, taskId, itemId, isCompleted) {
  return request(`/organizations/${organizationId}/tasks/${taskId}/checklist/${itemId}/`, {
    token, method: 'PATCH', body: { is_completed: isCompleted },
  })
}

export function removeTaskChecklistItem(token, organizationId, taskId, itemId) {
  return request(`/organizations/${organizationId}/tasks/${taskId}/checklist/${itemId}/`, {
    token, method: 'DELETE',
  })
}

export function performTaskAction(token, organizationId, taskId, action, values = {}) {
  return request(`/organizations/${organizationId}/tasks/${taskId}/${action}/`, {
    token,
    method: 'POST',
    ...(Object.keys(values).length ? { body: values } : {}),
  })
}

export function logout(token) {
  return request('/auth/logout/', { token: token || COOKIE_SESSION, method: 'POST', body: {} })
    .finally(clearSession)
}
