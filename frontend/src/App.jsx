import { useEffect, useMemo, useState } from 'react'
import {
  acceptInvitation, addTaskDependency, cancelInvitation, clearSession, clockIn, clockOut, createTimesheet, transitionTimesheet, updateTimesheet, listAttendanceCorrections, createAttendanceCorrection, transitionAttendanceCorrection, listAttendanceMonthlySummary, listShiftPatterns, listShiftAssignments, createShiftPattern, createShiftAssignment, listLeaveBalances, createLeaveType, updateLeaveType, createLeaveRequest, transitionLeaveRequest, createAnnouncement, createAsset, createAutomationRule, createCalendarEvent, createCalendarFeed, revokeCalendarFeed, createEmployee, createEmployeeLifecycleChecklist, createEmployeeLifecycleChecklistTemplate, offboardEmployee, resetEmployeePassword, updateEmployeeLifecycleChecklistItem, createInvitation, deleteEmployeeDocument, disableEmployeeDocumentRetentionPolicy, downloadEmployeeDocument, createHelpdeskTicket, createHelpdeskTicketMessage, uploadHelpdeskTicketAttachment, downloadHelpdeskTicketAttachment, createMembership, createOrganization, createProject, createProjectMilestone, createTask, createTaskChecklistItem, createTaskTemplate, getEmployeeDocumentRetentionPolicy, getSession, listOrganizations, resendInvitation, uploadEmployeeDocument, updateEmployeeDocumentRetentionPolicy, updateHelpdeskSlaPolicy,
  analyticsReportExportUrl, auditEventExportUrl, timesheetExportUrl, getAnalyticsSummary, listAutomationExecutions, listAutomationRules, listNotifications, loadWorkspace, login, logout, markNotificationRead, openNotificationSocket, performTaskAction, removeAutomationRule, removeTaskChecklistItem, removeTaskDependency, removeTaskTemplate, retryAutomationExecution, restoreSession, saveSession, updateAutomationRule, updateHelpdeskTicket, updateProjectMilestone, updateTaskChecklistItem, updateTaskTemplate,
  actOnPerformanceReview, createPerformanceGoal, createPerformanceReview, getPerformanceData, updatePerformanceGoal,
  disconnectGoogleCalendar, getGoogleCalendarConnection, startGoogleCalendarConnection, syncGoogleCalendar,
} from './api.js'
import { AnnouncementsView, AppFrame, AssetsView, AttendanceView, AutomationView, CalendarView, DashboardHome, DocumentsView, HelpdeskView, InvitationAcceptView, LoadingState, LoginScreen, NotificationsView, OrganizationSetup, PeopleView, ProjectsView, ReportsView, TaskListView, TimesheetsView, LeaveView, ShiftsView, PerformanceView } from './components.jsx'
import './styles.css'

const managementRoles = new Set(['COMPANY_ADMIN', 'HR_ADMIN', 'MANAGER', 'TEAM_LEAD'])
const privateDocumentRoles = new Set(['COMPANY_ADMIN', 'HR_ADMIN', 'MANAGER', 'EMPLOYEE'])
const emptyReportFilters = { start_date: '', end_date: '', department_id: '', team_id: '', employee_id: '', project_id: '', task_status: '' }

export default function App() {
  const [session, setSession] = useState(() => getSession())
  const [organizations, setOrganizations] = useState([])
  const [organization, setOrganization] = useState(null)
  const [workspace, setWorkspace] = useState({ employees: [], tasks: [], teams: [], projects: [], memberships: [], invitations: [], task_templates: [], attendance: [], attendance_corrections: [], shift_patterns: [], shift_assignments: [], timesheets: [], leave_types: [], leave_requests: [], leave_balances: [], helpdesk_tickets: [], helpdesk_sla_policy: null, calendar_events: [], announcements: [], assets: [], employee_documents: [], employee_document_retention_policy: null, departments: [] })
  const [analytics, setAnalytics] = useState(null)
  const [performance, setPerformance] = useState({ performance_reviews: [], performance_goals: [] })
  const [calendarFeedUrl, setCalendarFeedUrl] = useState('')
  const [googleCalendarConnected, setGoogleCalendarConnected] = useState(false)
  const [automationRules, setAutomationRules] = useState([])
  const [automationExecutions, setAutomationExecutions] = useState([])
  const [reportPeriodDays, setReportPeriodDays] = useState(30)
  const [reportFilters, setReportFilters] = useState(emptyReportFilters)
  const [loadingAnalytics, setLoadingAnalytics] = useState(false)
  const [notifications, setNotifications] = useState([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [view, setView] = useState('overview')
  const [busy, setBusy] = useState(false)
  const [busyTask, setBusyTask] = useState(null)
  const [loadingWorkspace, setLoadingWorkspace] = useState(false)
  const [loadingOrganizations, setLoadingOrganizations] = useState(() => Boolean(getSession()?.access))
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    let active = true
    restoreSession().then(restored => {
      if (active && restored) setSession(current => current || restored)
    })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!session?.access) return undefined
    let active = true
    setLoadingOrganizations(true)
    listOrganizations(session.access)
      .then(items => {
        if (!active) return
        setOrganizations(items)
        if (!organization || !items.some(item => item.id === organization.id)) setLoadingWorkspace(true)
        setOrganization(current => current && items.some(item => item.id === current.id) ? current : items[0] || null)
      })
      .catch(reason => {
        if (!active) return
        setError(reason.message)
        clearSession()
        setSession(null)
      })
      .finally(() => { if (active) setLoadingOrganizations(false) })
    return () => { active = false }
  }, [session?.access])

  useEffect(() => {
    if (!session?.access || !organization?.id) return undefined
    let active = true
    setLoadingWorkspace(true)
    setError('')
    loadWorkspace(session.access, organization.id, organization.membership_role !== 'EMPLOYEE', privateDocumentRoles.has(organization.membership_role), managementRoles.has(organization.membership_role), ['COMPANY_ADMIN', 'HR_ADMIN'].includes(organization.membership_role), ['COMPANY_ADMIN', 'HR_ADMIN'].includes(organization.membership_role))
      .then(data => { if (active) setWorkspace(data) })
      .catch(reason => { if (active) setError(reason.message) })
      .finally(() => { if (active) setLoadingWorkspace(false) })
    return () => { active = false }
  }, [session?.access, organization?.id])

  useEffect(() => {
    setReportPeriodDays(30)
    setReportFilters({ ...emptyReportFilters })
  }, [organization?.id])

  useEffect(() => {
    if (!session?.access || !organization?.id) return undefined
    let active = true
    let pending = false
    const refreshWorkspace = () => {
      if (pending || document.visibilityState === 'hidden') return
      pending = true
      loadWorkspace(session.access, organization.id, organization.membership_role !== 'EMPLOYEE', privateDocumentRoles.has(organization.membership_role), managementRoles.has(organization.membership_role), ['COMPANY_ADMIN', 'HR_ADMIN'].includes(organization.membership_role), ['COMPANY_ADMIN', 'HR_ADMIN'].includes(organization.membership_role))
        .then(data => { if (active) setWorkspace(data) })
        .catch(() => {})
        .finally(() => { pending = false })
    }
    const timer = window.setInterval(refreshWorkspace, 30_000)
    return () => { active = false; window.clearInterval(timer) }
  }, [session?.access, organization?.id])

  useEffect(() => {
    if (view !== 'reports' || !session?.access || !organization?.id) return undefined
    let active = true
    const customDateIncomplete = reportPeriodDays === 'CUSTOM' && (!reportFilters.start_date || !reportFilters.end_date)
    if (customDateIncomplete) {
      setAnalytics(null)
      setLoadingAnalytics(false)
      setError('')
      return undefined
    }
    setAnalytics(null)
    setLoadingAnalytics(true)
    setError('')
    getAnalyticsSummary(session.access, organization.id, reportPeriodDays, reportFilters)
      .then(report => { if (active) setAnalytics(report) })
      .catch(reason => { if (active) setError(reason.message) })
      .finally(() => { if (active) setLoadingAnalytics(false) })
    return () => { active = false }
  }, [view, session?.access, organization?.id, reportPeriodDays, reportFilters])

  useEffect(() => {
    if (view !== 'performance' || !session?.access || !organization?.id) return undefined
    let active = true
    getPerformanceData(session.access, organization.id)
      .then(data => { if (active) setPerformance(data) })
      .catch(reason => { if (active) setError(reason.message) })
    return () => { active = false }
  }, [view, session?.access, organization?.id])

  useEffect(() => {
    if (view !== 'calendar' || !session?.access || !organization?.id) return undefined
    let active = true
    getGoogleCalendarConnection(session.access, organization.id)
      .then(result => { if (active) setGoogleCalendarConnected(Boolean(result.connected)) })
      .catch(reason => { if (active) setError(reason.message) })
    return () => { active = false }
  }, [view, session?.access, organization?.id])

  const refreshPerformance = async () => {
    const data = await getPerformanceData(session.access, organization.id)
    setPerformance(data)
    return data
  }

  const handlePerformanceReviewCreate = async values => {
    setBusy(true); setError(''); setSuccess('')
    try { await createPerformanceReview(session.access, organization.id, values); await refreshPerformance(); setSuccess('Performance review saved as a draft.'); return true }
    catch (reason) { setError(reason.message); return false }
    finally { setBusy(false) }
  }

  const handlePerformanceReviewAction = async (reviewId, action) => {
    setBusy(true); setError(''); setSuccess('')
    try { await actOnPerformanceReview(session.access, organization.id, reviewId, action); await refreshPerformance(); setSuccess(action === 'share' ? 'Review shared with the employee.' : 'Review acknowledged.'); return true }
    catch (reason) { setError(reason.message); return false }
    finally { setBusy(false) }
  }

  const handlePerformanceGoalCreate = async values => {
    setBusy(true); setError(''); setSuccess('')
    try { await createPerformanceGoal(session.access, organization.id, values); await refreshPerformance(); setSuccess('Performance goal created.'); return true }
    catch (reason) { setError(reason.message); return false }
    finally { setBusy(false) }
  }

  const handlePerformanceGoalUpdate = async (goalId, values) => {
    setBusy(true); setError(''); setSuccess('')
    try { await updatePerformanceGoal(session.access, organization.id, goalId, values); await refreshPerformance(); setSuccess('Goal progress updated.'); return true }
    catch (reason) { setError(reason.message); return false }
    finally { setBusy(false) }
  }

  useEffect(() => {
    if (view !== 'automation' || !session?.access || !organization?.id || !managementRoles.has(organization.membership_role)) return undefined
    let active = true
    Promise.all([
      listAutomationRules(session.access, organization.id),
      listAutomationExecutions(session.access, organization.id),
    ]).then(([rules, executions]) => {
      if (active) { setAutomationRules(rules); setAutomationExecutions(executions) }
    }).catch(reason => { if (active) setError(reason.message) })
    return () => { active = false }
  }, [view, session?.access, organization?.id, organization?.membership_role])

  useEffect(() => {
    if (!session?.access || !organization?.id) return undefined
    let active = true
    let pending = false
    let socketConnected = false
    const refreshInbox = (force = false) => {
      if (pending || (socketConnected && !force)) return
      pending = true
      listNotifications(session.access, organization.id)
        .then(inbox => {
          if (!active) return
          setNotifications(inbox.results || [])
          setUnreadCount(inbox.unread_count || 0)
        })
        .catch(() => {})
        .finally(() => { pending = false })
    }
    refreshInbox(true)
    let socket
    try {
      socket = openNotificationSocket(session.access, organization.id)
      if (socket) {
        socket.addEventListener('open', () => { socketConnected = true })
        socket.addEventListener('close', () => { socketConnected = false })
        socket.addEventListener('message', event => {
          try {
            const message = JSON.parse(event.data)
            if (!active || message.type !== 'notification.created' || !message.notification) return
            const incoming = message.notification
            setNotifications(current => current.some(item => item.id === incoming.id) ? current : [incoming, ...current])
            if (!incoming.read_at) setUnreadCount(current => current + 1)
            loadWorkspace(session.access, organization.id, organization.membership_role !== 'EMPLOYEE', privateDocumentRoles.has(organization.membership_role), managementRoles.has(organization.membership_role), ['COMPANY_ADMIN', 'HR_ADMIN'].includes(organization.membership_role), ['COMPANY_ADMIN', 'HR_ADMIN'].includes(organization.membership_role))
              .then(data => { if (active) setWorkspace(data) })
              .catch(() => {})
          } catch {
            return
          }
        })
      }
    } catch {
      socket = null
    }
    const timer = window.setInterval(() => refreshInbox(), 30_000)
    return () => { active = false; window.clearInterval(timer); socket?.close() }
  }, [session?.access, organization?.id])

  const handleLogin = async (email, password) => {
    setBusy(true)
    setError('')
    try {
      const tokens = await login(email, password)
      const authenticated = { ...tokens, email }
      setLoadingOrganizations(true)
      saveSession(authenticated)
      setSession(authenticated)
    } catch (reason) {
      setError(reason.message)
    } finally {
      setBusy(false)
    }
  }

  const handleOrganizationCreate = async (name, timezone) => {
    setBusy(true)
    setError('')
    try {
      const created = await createOrganization(session.access, name, timezone)
      setOrganizations(items => [created, ...items])
      setOrganization(created)
    } catch (reason) {
      setError(reason.message)
    } finally {
      setBusy(false)
    }
  }

  const handleAction = async (taskId, action, values) => {
    setBusyTask(taskId)
    setError('')
    setSuccess('')
    try {
      const updated = values === undefined
        ? await performTaskAction(session.access, organization.id, taskId, action)
        : await performTaskAction(session.access, organization.id, taskId, action, values)
      setWorkspace(current => ({ ...current, tasks: current.tasks.map(task => task.id === taskId ? updated : task) }))
      setSuccess(action === 'approve' ? 'Task approved.' : action === 'reject' ? 'Changes requested.' : action === 'submit' ? 'Task submitted for review.' : `Task ${action === 'accept' ? 'accepted' : 'started'}.`)
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusyTask(null)
    }
  }

  const handleTaskCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const created = await createTask(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, tasks: [created, ...current.tasks] }))
      setSuccess('Task assigned.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleTaskTemplateCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const template = await createTaskTemplate(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, task_templates: [...(current.task_templates || []), template] }))
      setSuccess('Task template saved.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleTaskTemplateUpdate = async (templateId, values) => {
    setError('')
    setSuccess('')
    try {
      const template = await updateTaskTemplate(session.access, organization.id, templateId, values)
      setWorkspace(current => ({ ...current, task_templates: (current.task_templates || []).map(item => item.id === templateId ? template : item) }))
      setSuccess('Task template updated.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    }
  }

  const handleTaskTemplateRemove = async templateId => {
    setError('')
    setSuccess('')
    try {
      await removeTaskTemplate(session.access, organization.id, templateId)
      setWorkspace(current => ({ ...current, task_templates: (current.task_templates || []).filter(item => item.id !== templateId) }))
      setSuccess('Task template removed.')
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleShiftPatternCreate = async values => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const pattern = await createShiftPattern(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, shift_patterns: [...(current.shift_patterns || []), pattern] }))
      setSuccess('Shift pattern saved.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleShiftAssignmentCreate = async values => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const assignment = await createShiftAssignment(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, shift_assignments: [assignment, ...(current.shift_assignments || [])] }))
      setSuccess('Shift assigned.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleAttendanceCorrectionCreate = async values => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const correction = await createAttendanceCorrection(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, attendance_corrections: [correction, ...(current.attendance_corrections || [])] }))
      setSuccess('Correction request sent for manager review.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleAttendanceCorrectionAction = async (id, action, comment = '') => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const correction = await transitionAttendanceCorrection(session.access, organization.id, id, action, comment)
      const attendanceSummary = action === 'approve' ? await listAttendanceMonthlySummary(session.access, organization.id) : workspace.attendance_summary
      setWorkspace(current => ({
        ...current,
        attendance_summary: attendanceSummary,
        attendance_corrections: (current.attendance_corrections || []).map(item => item.id === id ? correction : item),
        attendance: action === 'approve' ? (current.attendance || []).map(item => item.id === correction.attendance_record_id ? { ...item, started_at: correction.attendance_started_at, ended_at: correction.attendance_ended_at } : item) : current.attendance,
      }))
      setSuccess(action === 'approve' ? 'Attendance correction approved.' : action === 'reject' ? 'Attendance correction rejected.' : 'Correction request cancelled.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleLeaveTypeCreate = async values => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const leaveType = await createLeaveType(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, leave_types: [...(current.leave_types || []), leaveType] }))
      setSuccess('Leave type saved.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleLeaveTypeUpdate = async (id, values) => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const leaveType = await updateLeaveType(session.access, organization.id, id, values)
      setWorkspace(current => ({ ...current, leave_types: (current.leave_types || []).map(item => item.id === id ? leaveType : item) }))
      setSuccess('Leave type updated.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleLeaveRequestCreate = async values => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const leave = await createLeaveRequest(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, leave_requests: [leave, ...(current.leave_requests || [])] }))
      setSuccess('Leave request sent for review.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleLeaveAction = async (id, action, comment = '') => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const leave = await transitionLeaveRequest(session.access, organization.id, id, action, comment)
      const balances = ['approve', 'cancel'].includes(action) ? await listLeaveBalances(session.access, organization.id) : workspace.leave_balances
      setWorkspace(current => ({ ...current, leave_requests: (current.leave_requests || []).map(item => item.id === id ? leave : item), leave_balances: balances }))
      setSuccess(action === 'approve' ? 'Leave approved.' : action === 'reject' ? 'Leave returned with a review note.' : 'Leave request cancelled.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleTimesheetCreate = async values => {
    const token = session?.access
    if (!token || !organization) return
    setBusy(true); setError(''); setSuccess('')
    try {
      const sheet = await createTimesheet(token, organization.id, values)
      setWorkspace(current => ({ ...current, timesheets: [sheet, ...(current.timesheets || [])] }))
      setSuccess('Draft timesheet created.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleTimesheetUpdate = async (id, values) => {
    const token = session?.access
    if (!token || !organization) return
    setBusy(true); setError(''); setSuccess('')
    try {
      const sheet = await updateTimesheet(token, organization.id, id, values)
      setWorkspace(current => ({ ...current, timesheets: (current.timesheets || []).map(item => item.id === id ? sheet : item) }))
      setSuccess('Correction saved. Review it and submit again.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleTimesheetTransition = async (id, action, comment = '') => {
    const token = session?.access
    if (!token || !organization) return
    setBusy(true); setError(''); setSuccess('')
    try {
      const sheet = await transitionTimesheet(token, organization.id, id, action, comment)
      setWorkspace(current => ({ ...current, timesheets: (current.timesheets || []).map(item => item.id === id ? sheet : item) }))
      setSuccess(action === 'approve' ? 'Timesheet approved.' : action === 'reject' ? 'Timesheet returned for correction.' : 'Timesheet submitted for review.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleAttendanceAction = async action => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const record = action === 'clock-in'
        ? await clockIn(session.access, organization.id)
        : await clockOut(session.access, organization.id)
      setWorkspace(current => ({
        ...current,
        attendance: action === 'clock-in'
          ? [record, ...(current.attendance || [])]
          : (current.attendance || []).map(item => item.id === record.id ? record : item),
      }))
      setSuccess(action === 'clock-in' ? 'You are clocked in.' : 'You are clocked out.')
    } catch (reason) {
      setError(reason.message)
    } finally {
      setBusy(false)
    }
  }

  const handleHelpdeskCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const ticket = await createHelpdeskTicket(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, helpdesk_tickets: [ticket, ...(current.helpdesk_tickets || [])] }))
      setSuccess('Support ticket submitted.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleHelpdeskAttachmentUpload = async (ticketId, file) => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const attachment = await uploadHelpdeskTicketAttachment(session.access, organization.id, ticketId, file)
      setWorkspace(current => ({ ...current, helpdesk_tickets: (current.helpdesk_tickets || []).map(ticket => ticket.id === ticketId ? { ...ticket, attachments: [...(ticket.attachments || []), attachment] } : ticket) }))
      setSuccess('Ticket attachment uploaded securely.')
      return true
    } catch (reason) { setError(reason.message); return false }
    finally { setBusy(false) }
  }

  const handleHelpdeskAttachmentDownload = async (ticketId, attachment) => {
    try {
      const blob = await downloadHelpdeskTicketAttachment(session.access, organization.id, ticketId, attachment.id)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url; link.download = attachment.original_filename || 'ticket-attachment'
      document.body.append(link); link.click(); link.remove(); URL.revokeObjectURL(url)
    } catch (reason) { setError(reason.message) }
  }

  const handleHelpdeskStatus = async (ticketId, nextStatus) => {
    setError('')
    setSuccess('')
    try {
      const ticket = await updateHelpdeskTicket(session.access, organization.id, ticketId, { status: nextStatus })
      setWorkspace(current => ({ ...current, helpdesk_tickets: (current.helpdesk_tickets || []).map(item => item.id === ticketId ? ticket : item) }))
      setSuccess('Ticket status updated.')
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleHelpdeskReply = async (ticketId, body) => {
    setError('')
    setSuccess('')
    try {
      const message = await createHelpdeskTicketMessage(session.access, organization.id, ticketId, body)
      setWorkspace(current => ({
        ...current,
        helpdesk_tickets: (current.helpdesk_tickets || []).map(item => item.id === ticketId
          ? { ...item, messages: [...(item.messages || []), message] }
          : item),
      }))
      setSuccess('Reply added to ticket.')
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleHelpdeskSlaUpdate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const policy = await updateHelpdeskSlaPolicy(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, helpdesk_sla_policy: policy }))
      setSuccess('Helpdesk SLA targets saved.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleCalendarCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const event = await createCalendarEvent(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, calendar_events: [...(current.calendar_events || []), event].sort((a, b) => a.starts_at.localeCompare(b.starts_at)) }))
      setSuccess('Team event created.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleCalendarFeedCreate = async () => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const feed = await createCalendarFeed(session.access, organization.id)
      setCalendarFeedUrl(feed.url)
      setSuccess('Calendar subscription link created. Add it as an internet calendar in your calendar app.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleCalendarFeedRevoke = async () => {
    setBusy(true); setError(''); setSuccess('')
    try {
      await revokeCalendarFeed(session.access, organization.id)
      setCalendarFeedUrl('')
      setSuccess('Calendar subscription link revoked.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleGoogleCalendarConnect = async () => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const result = await startGoogleCalendarConnection(session.access, organization.id)
      window.location.assign(result.authorization_url)
    } catch (reason) { setError(reason.message); setBusy(false) }
  }

  const handleGoogleCalendarSync = async () => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const result = await syncGoogleCalendar(session.access, organization.id)
      const counts = result.results
      setSuccess(`Google Calendar synced: ${counts.created} added, ${counts.updated} updated, ${counts.deleted} removed.`)
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleGoogleCalendarDisconnect = async () => {
    setBusy(true); setError(''); setSuccess('')
    try {
      await disconnectGoogleCalendar(session.access, organization.id)
      setGoogleCalendarConnected(false)
      setSuccess('Google Calendar disconnected.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleAnnouncementCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const announcement = await createAnnouncement(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, announcements: [announcement, ...(current.announcements || [])] }))
      setSuccess('Announcement published to your organization.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleAssetCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const asset = await createAsset(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, assets: [...(current.assets || []), asset].sort((a, b) => a.asset_code.localeCompare(b.asset_code)) }))
      setSuccess('Asset registered.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleDocumentUpload = async formData => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const saved = await uploadEmployeeDocument(session.access, organization.id, formData)
      setWorkspace(current => ({ ...current, employee_documents: [saved, ...(current.employee_documents || [])] }))
      setSuccess('Private document uploaded.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleDocumentDownload = async item => {
    setError('')
    try {
      const blob = await downloadEmployeeDocument(session.access, organization.id, item.id)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = item.filename || `${item.title}.pdf`
      link.click()
      URL.revokeObjectURL(url)
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleDocumentDelete = async documentId => {
    setError('')
    setSuccess('')
    try {
      await deleteEmployeeDocument(session.access, organization.id, documentId)
      setWorkspace(current => ({ ...current, employee_documents: (current.employee_documents || []).filter(item => item.id !== documentId) }))
      setSuccess('Document deleted.')
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleDocumentRetentionUpdate = async retentionDays => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const saved = await updateEmployeeDocumentRetentionPolicy(session.access, organization.id, retentionDays)
      setWorkspace(current => ({ ...current, employee_document_retention_policy: saved }))
      setSuccess(`Document retention set to ${saved.retention_days} days.`)
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleDocumentRetentionDisable = async () => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      await disableEmployeeDocumentRetentionPolicy(session.access, organization.id)
      setWorkspace(current => ({ ...current, employee_document_retention_policy: { enabled: false } }))
      setSuccess('Automatic document deletion disabled.')
    } catch (reason) {
      setError(reason.message)
    } finally {
      setBusy(false)
    }
  }

  const handleTaskDependencyAdd = async (taskId, dependsOnId) => {
    setError('')
    setSuccess('')
    try {
      const dependency = await addTaskDependency(session.access, organization.id, taskId, dependsOnId)
      setWorkspace(current => ({
        ...current,
        tasks: current.tasks.map(task => task.id === taskId
          ? {
              ...task,
              dependencies: [...(task.dependencies || []), dependency],
              blocked_by_dependencies: task.blocked_by_dependencies || dependency.depends_on_status !== 'APPROVED',
              unmet_dependency_count: (task.unmet_dependency_count || 0) + (dependency.depends_on_status === 'APPROVED' ? 0 : 1),
            }
          : task),
      }))
      setSuccess('Task prerequisite added.')
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleTaskDependencyRemove = async (taskId, dependencyId) => {
    setError('')
    setSuccess('')
    try {
      await removeTaskDependency(session.access, organization.id, taskId, dependencyId)
      setWorkspace(current => ({
        ...current,
        tasks: current.tasks.map(task => {
          if (task.id !== taskId) return task
          const dependencies = (task.dependencies || []).filter(item => item.id !== dependencyId)
          const unmet = dependencies.filter(item => item.depends_on_status !== 'APPROVED').length
          return { ...task, dependencies, blocked_by_dependencies: unmet > 0, unmet_dependency_count: unmet }
        }),
      }))
      setSuccess('Task prerequisite removed.')
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleTaskChecklistCreate = async (taskId, title) => {
    setError('')
    setSuccess('')
    try {
      const item = await createTaskChecklistItem(session.access, organization.id, taskId, title)
      setWorkspace(current => ({
        ...current,
        tasks: current.tasks.map(task => task.id === taskId
          ? { ...task, checklist_items: [...(task.checklist_items || []), item] }
          : task),
      }))
      setSuccess('Checklist item added.')
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleTaskChecklistUpdate = async (taskId, itemId, isCompleted) => {
    setError('')
    try {
      const item = await updateTaskChecklistItem(session.access, organization.id, taskId, itemId, isCompleted)
      setWorkspace(current => ({
        ...current,
        tasks: current.tasks.map(task => task.id === taskId
          ? { ...task, checklist_items: (task.checklist_items || []).map(entry => entry.id === itemId ? item : entry) }
          : task),
      }))
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleTaskChecklistRemove = async (taskId, itemId) => {
    setError('')
    try {
      await removeTaskChecklistItem(session.access, organization.id, taskId, itemId)
      setWorkspace(current => ({
        ...current,
        tasks: current.tasks.map(task => task.id === taskId
          ? { ...task, checklist_items: (task.checklist_items || []).filter(item => item.id !== itemId) }
          : task),
      }))
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleProjectCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const created = await createProject(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, projects: [created, ...(current.projects || [])] }))
      setSuccess('Project created.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleProjectMilestoneCreate = async (projectId, values) => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const milestone = await createProjectMilestone(session.access, organization.id, projectId, values)
      setWorkspace(current => ({
        ...current,
        projects: current.projects.map(project => project.id === projectId
          ? { ...project, milestones: [...(project.milestones || []), milestone] }
          : project),
      }))
      setSuccess('Project milestone added.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleProjectMilestoneStatus = async (projectId, milestoneId, status) => {
    setError('')
    setSuccess('')
    try {
      const milestone = await updateProjectMilestone(session.access, organization.id, projectId, milestoneId, { status })
      setWorkspace(current => ({
        ...current,
        projects: current.projects.map(project => project.id === projectId
          ? { ...project, milestones: (project.milestones || []).map(item => item.id === milestoneId ? milestone : item) }
          : project),
      }))
      setSuccess('Milestone status updated.')
    } catch (reason) {
      setError(reason.message)
    }
  }

  const handleEmployeeCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const created = await createEmployee(session.access, organization.id, values)
      setWorkspace(current => ({
        ...current,
        employees: [...current.employees, created],
        teams: created.team_id && !current.teams.some(team => team.id === created.team_id)
          ? [...current.teams, { id: created.team_id, name: created.team_name || 'General' }]
          : current.teams,
      }))
      setSuccess(values.email ? `Employee account ${created.employee_code} created and added to your organization.` : 'Employee profile created.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleEmployeePasswordReset = async (employeeId, password) => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      await resetEmployeePassword(session.access, organization.id, employeeId, password)
      setSuccess('Employee password updated. Their existing sessions were signed out.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleLifecycleChecklistCreate = async values => {
    setBusy(true)
    setError('')
    try {
      const checklist = await createEmployeeLifecycleChecklist(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, employee_lifecycle_checklists: [checklist, ...(current.employee_lifecycle_checklists || [])] }))
      setSuccess(`${values.kind === 'ONBOARDING' ? 'Onboarding' : 'Offboarding'} checklist created.`)
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleLifecycleTemplateCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const template = await createEmployeeLifecycleChecklistTemplate(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, employee_lifecycle_checklist_templates: [template, ...(current.employee_lifecycle_checklist_templates || [])] }))
      setSuccess(`${values.kind === 'ONBOARDING' ? 'Onboarding' : 'Offboarding'} template saved.`)
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleEmployeeOffboard = async (employeeId, checklistId) => {
    if (!window.confirm('Complete offboarding and deactivate this employee’s organization access?')) return
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const employee = await offboardEmployee(session.access, organization.id, employeeId, checklistId)
      setWorkspace(current => ({
        ...current,
        employees: current.employees.map(item => item.id === employee.id ? employee : item),
        memberships: current.memberships.map(item => item.user_id === employee.user_id ? { ...item, is_active: false } : item),
      }))
      setSuccess('Employee access deactivated after the completed offboarding checklist.')
    } catch (reason) {
      setError(reason.message)
    } finally {
      setBusy(false)
    }
  }

  const handleLifecycleChecklistItemUpdate = async (checklistId, itemId, isComplete) => {
    setBusy(true)
    setError('')
    try {
      const updated = await updateEmployeeLifecycleChecklistItem(session.access, organization.id, checklistId, itemId, isComplete)
      setWorkspace(current => ({
        ...current,
        employee_lifecycle_checklists: (current.employee_lifecycle_checklists || []).map(item => item.id === updated.id ? updated : item),
      }))
    } catch (reason) {
      setError(reason.message)
    } finally {
      setBusy(false)
    }
  }

  const handleInvitationCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const invitation = await createInvitation(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, invitations: [invitation, ...(current.invitations || [])] }))
      setSuccess(`Access invitation created for ${invitation.email}. Share the secure link below.`)
      return invitation
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleInvitationCancel = async invitation => {
    setBusy(true); setError(''); setSuccess('')
    try {
      await cancelInvitation(session.access, organization.id, invitation.id)
      setWorkspace(current => ({ ...current, invitations: current.invitations.map(item => item.id === invitation.id ? { ...item, status: 'CANCELLED' } : item) }))
      setSuccess('Invitation cancelled.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleInvitationResend = async invitation => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const resent = await resendInvitation(session.access, organization.id, invitation.id)
      setWorkspace(current => ({ ...current, invitations: current.invitations.map(item => item.id === invitation.id ? resent : item) }))
      setSuccess(`A fresh invitation link is ready for ${invitation.email}.`)
      return resent
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleInvitationAccept = async (token, password) => acceptInvitation(token, password)

  const handleMemberCreate = async email => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const created = await createMembership(session.access, organization.id, email)
      setWorkspace(current => ({ ...current, memberships: [...(current.memberships || []), created] }))
      setSuccess('Verified account added to this organization.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const handleNotificationRead = async notificationId => {
    setError('')
    try {
      const updated = await markNotificationRead(session.access, organization.id, notificationId)
      setNotifications(current => current.map(item => item.id === notificationId ? { ...item, ...updated } : item))
      setUnreadCount(current => Math.max(0, current - 1))
    } catch (reason) {
      setError(reason.message)
    }
  }

  const refreshAutomation = async () => {
    const [rules, executions] = await Promise.all([
      listAutomationRules(session.access, organization.id),
      listAutomationExecutions(session.access, organization.id),
    ])
    setAutomationRules(rules)
    setAutomationExecutions(executions)
  }

  const handleAutomationCreate = async values => {
    setBusy(true); setError(''); setSuccess('')
    try {
      const rule = await createAutomationRule(session.access, organization.id, values)
      await refreshAutomation()
      setSuccess('Automation rule saved.')
      return rule
    } catch (reason) { setError(reason.message); return null }
    finally { setBusy(false) }
  }

  const handleAutomationToggle = async rule => {
    setBusy(true); setError(''); setSuccess('')
    try {
      await updateAutomationRule(session.access, organization.id, rule.id, { is_enabled: !rule.is_enabled })
      await refreshAutomation()
      setSuccess(rule.is_enabled ? 'Automation rule paused.' : 'Automation rule enabled.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleAutomationDelete = async rule => {
    setBusy(true); setError(''); setSuccess('')
    try {
      await removeAutomationRule(session.access, organization.id, rule.id)
      await refreshAutomation()
      setSuccess('Automation rule archived; its execution history was kept.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleAutomationRetry = async execution => {
    setBusy(true); setError(''); setSuccess('')
    try {
      await retryAutomationExecution(session.access, organization.id, execution.id)
      await refreshAutomation()
      setSuccess('Automation execution retried.')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  const handleLogout = async () => {
    const token = session?.access
    const pendingLogout = token ? logout(token) : Promise.resolve()
    clearSession()
    setSession(null)
    setOrganization(null)
    setOrganizations([])
    setWorkspace({ employees: [], tasks: [], teams: [], projects: [], memberships: [] })
    pendingLogout.catch(() => {})
  }

  const role = organization?.membership_role
  const visibleTasks = useMemo(
    () => view === 'approvals' ? workspace.tasks.filter(task => task.status === 'SUBMITTED_FOR_REVIEW') : workspace.tasks,
    [view, workspace.tasks],
  )

  const invitationRoute = window.location.pathname.replace(/\/$/, '') === '/accept-invitation'
  const invitationToken = invitationRoute ? new URLSearchParams(window.location.hash.replace(/^#/, '')).get('token') : null
  if (invitationRoute) return <InvitationAcceptView token={invitationToken} onAccept={handleInvitationAccept} />
  if (!session) return <LoginScreen onSubmit={handleLogin} error={error} busy={busy} />
  if (loadingOrganizations) return <main className="loading-shell"><LoadingState /></main>
  if (!organizations.length && !organization && error) return <main className="loading-shell"><p role="alert" className="inline-error">{error}</p><button className="button button-secondary" onClick={handleLogout}>Sign in again</button></main>
  if (!organization) return <OrganizationSetup onCreate={handleOrganizationCreate} error={error} busy={busy} />

  return <AppFrame organization={organization} role={role} view={view} setView={setView} email={session.email || ''} onLogout={handleLogout} unreadCount={unreadCount}>
    {organizations.length > 1 && <label className="organization-select">Organization<select aria-label="Organization" value={organization.id} onChange={event => setOrganization(organizations.find(item => item.id === event.target.value))}>{organizations.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
    {loadingWorkspace ? <LoadingState /> : <>
      {view === 'overview' && <DashboardHome organization={organization} role={role} employees={workspace.employees} tasks={workspace.tasks} onNavigate={setView} />}
      {view === 'projects' && <ProjectsView projects={workspace.projects || []} teams={workspace.teams || []} role={role} onCreate={handleProjectCreate} onMilestoneCreate={handleProjectMilestoneCreate} onMilestoneStatus={handleProjectMilestoneStatus} error={error} success={success} busy={busy} />}
      {view === 'reports' && managementRoles.has(role) && <ReportsView
        summary={analytics} error={error} periodDays={reportPeriodDays} filters={reportFilters}
        departments={workspace.departments || []} teams={workspace.teams || []} employees={workspace.employees || []} projects={workspace.projects || []}
        onPeriodChange={value => {
          setReportPeriodDays(value)
          if (value !== 'CUSTOM') setReportFilters(current => ({ ...current, start_date: '', end_date: '' }))
        }}
        onFilterChange={(key, value) => setReportFilters(current => ({ ...current, [key]: value }))}
        exportHref={analyticsReportExportUrl(organization.id, reportPeriodDays, reportFilters)}
        excelExportHref={analyticsReportExportUrl(organization.id, reportPeriodDays, reportFilters, 'xlsx')}
        pdfExportHref={analyticsReportExportUrl(organization.id, reportPeriodDays, reportFilters, 'pdf')}
      />}
      {view === 'performance' && <PerformanceView role={role} employees={workspace.employees || []} reviews={performance.performance_reviews || []} goals={performance.performance_goals || []} onReviewCreate={handlePerformanceReviewCreate} onReviewAction={handlePerformanceReviewAction} onGoalCreate={handlePerformanceGoalCreate} onGoalUpdate={handlePerformanceGoalUpdate} busy={busy} error={error} success={success} />}
      {view === 'automation' && managementRoles.has(role) && <AutomationView
        rules={automationRules} executions={automationExecutions} teams={workspace.teams || []} role={role}
        onCreate={handleAutomationCreate} onToggle={handleAutomationToggle} onDelete={handleAutomationDelete}
        onRetry={handleAutomationRetry} busy={busy} error={error} success={success}
      />}
      {view === 'leave' && <LeaveView role={role} leaveTypes={workspace.leave_types || []} leaveRequests={workspace.leave_requests || []} leaveBalances={workspace.leave_balances || []} onCreateType={handleLeaveTypeCreate} onUpdateType={handleLeaveTypeUpdate} onCreateRequest={handleLeaveRequestCreate} onAction={handleLeaveAction} busy={busy} error={error} success={success} />}
      {view === 'timesheets' && <TimesheetsView role={role} timesheets={workspace.timesheets || []} projects={workspace.projects || []} exportHref={timesheetExportUrl(organization.id)} onCreate={handleTimesheetCreate} onUpdate={handleTimesheetUpdate} onTransition={handleTimesheetTransition} busy={busy} error={error} success={success} />}
      {view === 'shifts' && <ShiftsView role={role} employees={workspace.employees || []} patterns={workspace.shift_patterns || []} assignments={workspace.shift_assignments || []} onCreatePattern={handleShiftPatternCreate} onAssign={handleShiftAssignmentCreate} busy={busy} error={error} success={success} />}
      {view === 'attendance' && <AttendanceView role={role} records={workspace.attendance || []} corrections={workspace.attendance_corrections || []} monthlySummary={workspace.attendance_summary} onCorrectionCreate={handleAttendanceCorrectionCreate} onCorrectionAction={handleAttendanceCorrectionAction} onClockIn={() => handleAttendanceAction('clock-in')} onClockOut={() => handleAttendanceAction('clock-out')} busy={busy} error={error} success={success} />}
      {view === 'helpdesk' && <HelpdeskView role={role} tickets={workspace.helpdesk_tickets || []} slaPolicy={workspace.helpdesk_sla_policy} onSlaUpdate={handleHelpdeskSlaUpdate} onCreate={handleHelpdeskCreate} onStatusUpdate={handleHelpdeskStatus} onReply={handleHelpdeskReply} onAttachmentUpload={handleHelpdeskAttachmentUpload} onAttachmentDownload={handleHelpdeskAttachmentDownload} busy={busy} error={error} success={success} />}
      {view === 'calendar' && <CalendarView events={workspace.calendar_events || []} teams={workspace.teams || []} role={role} feedUrl={calendarFeedUrl} googleConnected={googleCalendarConnected} onGoogleConnect={handleGoogleCalendarConnect} onGoogleSync={handleGoogleCalendarSync} onGoogleDisconnect={handleGoogleCalendarDisconnect} onFeedCreate={handleCalendarFeedCreate} onFeedRevoke={handleCalendarFeedRevoke} onCreate={handleCalendarCreate} busy={busy} error={error} success={success} />}
      {view === 'announcements' && <AnnouncementsView role={role} announcements={workspace.announcements || []} onCreate={handleAnnouncementCreate} busy={busy} error={error} success={success} />}
      {view === 'assets' && <AssetsView role={role} assets={workspace.assets || []} employees={workspace.employees || []} teams={workspace.teams || []} onCreate={handleAssetCreate} busy={busy} error={error} success={success} />}
      {view === 'documents' && privateDocumentRoles.has(role) && <DocumentsView role={role} employees={workspace.employees || []} documents={workspace.employee_documents || []} retentionPolicy={workspace.employee_document_retention_policy} onRetentionUpdate={handleDocumentRetentionUpdate} onRetentionDisable={handleDocumentRetentionDisable} onUpload={handleDocumentUpload} onDownload={handleDocumentDownload} onDelete={handleDocumentDelete} busy={busy} error={error} success={success} />}
      {view === 'inbox' && <NotificationsView notifications={notifications} unreadCount={unreadCount} onRead={handleNotificationRead} error={error} />}
      {view === 'people' && managementRoles.has(role) && <PeopleView employees={workspace.employees} memberships={workspace.memberships || []} invitations={workspace.invitations || []} teams={workspace.teams || []} lifecycleChecklists={workspace.employee_lifecycle_checklists || []} lifecycleTemplates={workspace.employee_lifecycle_checklist_templates || []} organizationName={organization.name} currentUserEmail={session.email || ''} auditExportHref={auditEventExportUrl(organization.id)} role={role} onCreate={handleEmployeeCreate} onResetPassword={handleEmployeePasswordReset} onLifecycleCreate={handleLifecycleChecklistCreate} onLifecycleTemplateCreate={handleLifecycleTemplateCreate} onLifecycleItemUpdate={handleLifecycleChecklistItemUpdate} onOffboardEmployee={handleEmployeeOffboard} onAddMember={handleMemberCreate} onInvite={handleInvitationCreate} onCancelInvitation={handleInvitationCancel} onResendInvitation={handleInvitationResend} error={error} success={success} busy={busy} />}
      {(view === 'tasks' || view === 'approvals') && <TaskListView tasks={visibleTasks} employees={workspace.employees} projects={workspace.projects || []} teams={workspace.teams || []} templates={workspace.task_templates || []} role={role} onAction={handleAction} onCreate={handleTaskCreate} onCreateTemplate={handleTaskTemplateCreate} onUpdateTemplate={handleTaskTemplateUpdate} onRemoveTemplate={handleTaskTemplateRemove} onAddDependency={handleTaskDependencyAdd} onRemoveDependency={handleTaskDependencyRemove} onChecklistCreate={handleTaskChecklistCreate} onChecklistUpdate={handleTaskChecklistUpdate} onChecklistRemove={handleTaskChecklistRemove} busyTask={busyTask} error={error} success={success} />}
      {view === 'people' && role === 'EMPLOYEE' && <DashboardHome organization={organization} role={role} employees={workspace.employees} tasks={workspace.tasks} onNavigate={setView} />}
    </>}
  </AppFrame>
}
