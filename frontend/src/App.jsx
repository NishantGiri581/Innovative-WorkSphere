import { useEffect, useMemo, useState } from 'react'
import {
  clearSession, createEmployee, createMembership, createOrganization, createTask, getSession, listOrganizations,
  getAnalyticsSummary, listNotifications, loadWorkspace, login, logout, markNotificationRead, openNotificationSocket, performTaskAction, restoreSession, saveSession,
} from './api.js'
import { AppFrame, DashboardHome, LoadingState, LoginScreen, NotificationsView, OrganizationSetup, PeopleView, ReportsView, TaskListView } from './components.jsx'
import './styles.css'

const managementRoles = new Set(['COMPANY_ADMIN', 'HR_ADMIN', 'MANAGER', 'TEAM_LEAD'])

export default function App() {
  const [session, setSession] = useState(() => getSession())
  const [organizations, setOrganizations] = useState([])
  const [organization, setOrganization] = useState(null)
  const [workspace, setWorkspace] = useState({ employees: [], tasks: [] })
  const [analytics, setAnalytics] = useState(null)
  const [reportPeriodDays, setReportPeriodDays] = useState(30)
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
    loadWorkspace(session.access, organization.id)
      .then(data => { if (active) setWorkspace(data) })
      .catch(reason => { if (active) setError(reason.message) })
      .finally(() => { if (active) setLoadingWorkspace(false) })
    return () => { active = false }
  }, [session?.access, organization?.id])

  useEffect(() => {
    if (!session?.access || !organization?.id) return undefined
    let active = true
    let pending = false
    const refreshWorkspace = () => {
      if (pending || document.visibilityState === 'hidden') return
      pending = true
      loadWorkspace(session.access, organization.id)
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
    setAnalytics(null)
    setLoadingAnalytics(true)
    setError('')
    getAnalyticsSummary(session.access, organization.id, reportPeriodDays)
      .then(report => { if (active) setAnalytics(report) })
      .catch(reason => { if (active) setError(reason.message) })
      .finally(() => { if (active) setLoadingAnalytics(false) })
    return () => { active = false }
  }, [view, session?.access, organization?.id, reportPeriodDays])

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
            loadWorkspace(session.access, organization.id)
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

  const handleEmployeeCreate = async values => {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const created = await createEmployee(session.access, organization.id, values)
      setWorkspace(current => ({ ...current, employees: [...current.employees, created] }))
      setSuccess('Employee profile created.')
      return true
    } catch (reason) {
      setError(reason.message)
      return false
    } finally {
      setBusy(false)
    }
  }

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

  const handleLogout = async () => {
    const token = session?.access
    const pendingLogout = token ? logout(token) : Promise.resolve()
    clearSession()
    setSession(null)
    setOrganization(null)
    setOrganizations([])
    setWorkspace({ employees: [], tasks: [], memberships: [] })
    pendingLogout.catch(() => {})
  }

  const role = organization?.membership_role
  const visibleTasks = useMemo(
    () => view === 'approvals' ? workspace.tasks.filter(task => task.status === 'SUBMITTED_FOR_REVIEW') : workspace.tasks,
    [view, workspace.tasks],
  )

  if (!session) return <LoginScreen onSubmit={handleLogin} error={error} busy={busy} />
  if (loadingOrganizations) return <main className="loading-shell"><LoadingState /></main>
  if (!organizations.length && !organization && error) return <main className="loading-shell"><p role="alert" className="inline-error">{error}</p><button className="button button-secondary" onClick={handleLogout}>Sign in again</button></main>
  if (!organization) return <OrganizationSetup onCreate={handleOrganizationCreate} error={error} busy={busy} />

  return <AppFrame organization={organization} role={role} view={view} setView={setView} email={session.email || ''} onLogout={handleLogout} unreadCount={unreadCount}>
    {organizations.length > 1 && <label className="organization-select">Organization<select aria-label="Organization" value={organization.id} onChange={event => setOrganization(organizations.find(item => item.id === event.target.value))}>{organizations.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
    {loadingWorkspace ? <LoadingState /> : <>
      {view === 'overview' && <DashboardHome organization={organization} role={role} employees={workspace.employees} tasks={workspace.tasks} onNavigate={setView} />}
      {view === 'reports' && managementRoles.has(role) && (loadingAnalytics ? <LoadingState /> : <ReportsView summary={analytics} error={error} periodDays={reportPeriodDays} onPeriodChange={setReportPeriodDays} />)}
      {view === 'inbox' && <NotificationsView notifications={notifications} unreadCount={unreadCount} onRead={handleNotificationRead} error={error} />}
      {view === 'people' && managementRoles.has(role) && <PeopleView employees={workspace.employees} memberships={workspace.memberships || []} role={role} onCreate={handleEmployeeCreate} onAddMember={handleMemberCreate} error={error} success={success} busy={busy} />}
      {(view === 'tasks' || view === 'approvals') && <TaskListView tasks={visibleTasks} employees={workspace.employees} role={role} onAction={handleAction} onCreate={handleTaskCreate} busyTask={busyTask} error={error} success={success} />}
      {view === 'people' && role === 'EMPLOYEE' && <DashboardHome organization={organization} role={role} employees={workspace.employees} tasks={workspace.tasks} onNavigate={setView} />}
    </>}
  </AppFrame>
}
