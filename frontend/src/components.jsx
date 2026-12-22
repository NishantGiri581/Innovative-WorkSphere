import { useState } from 'react'

const managementRoles = new Set(['COMPANY_ADMIN', 'HR_ADMIN', 'MANAGER', 'TEAM_LEAD'])
const adminRoles = new Set(['COMPANY_ADMIN', 'HR_ADMIN'])
const roleNames = {
  COMPANY_ADMIN: 'Company admin', HR_ADMIN: 'HR admin', MANAGER: 'Manager', TEAM_LEAD: 'Team lead', EMPLOYEE: 'Employee',
}
const taskStatuses = {
  ASSIGNED: 'Assigned', ACCEPTED: 'Accepted', IN_PROGRESS: 'In progress',
  SUBMITTED_FOR_REVIEW: 'Needs review', APPROVED: 'Approved', REJECTED: 'Changes requested', CANCELLED: 'Cancelled',
}

export function LoginScreen({ onSubmit, error, busy }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  return <main className="login-shell">
    <div className="login-brand"><span className="brand-mark">W</span><span>worksphere</span></div>
    <section className="login-panel">
      <p className="eyebrow">EMPLOYEE MANAGEMENT</p>
      <h1>Good work starts with a clear view.</h1>
      <p className="muted login-copy">Sign in to manage your people, tasks and approvals.</p>
      <form onSubmit={event => { event.preventDefault(); onSubmit(email.trim(), password) }}>
        <label htmlFor="login-email">Email address</label>
        <input id="login-email" type="email" autoComplete="username" value={email} onChange={event => setEmail(event.target.value)} required />
        <label htmlFor="login-password">Password</label>
        <input id="login-password" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required />
        {error && <p role="alert" className="form-error">{error}</p>}
        <button className="button button-primary login-submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <p className="login-footnote">Use your verified WorkSphere account to continue.</p>
    </section>
    <div className="login-side-note"><span>PEOPLE FIRST. WORK MADE CLEAR.</span><p>A steady rhythm for thoughtful teams.</p></div>
  </main>
}

export function OrganizationSetup({ onCreate, error, busy }) {
  const [name, setName] = useState('')
  const [timezone, setTimezone] = useState(Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC')
  return <main className="setup-shell">
    <div className="setup-card">
      <span className="brand-mark">W</span><p className="eyebrow">YOUR WORKSPACE</p>
      <h1>Create your organization</h1>
      <p className="muted">Start with the organization you'll manage in WorkSphere.</p>
      <form onSubmit={event => { event.preventDefault(); onCreate(name.trim(), timezone) }}>
        <label htmlFor="organization-name">Organization name</label>
        <input id="organization-name" value={name} onChange={event => setName(event.target.value)} required />
        <label htmlFor="organization-timezone">Time zone</label>
        <input id="organization-timezone" value={timezone} onChange={event => setTimezone(event.target.value)} required />
        {error && <p role="alert" className="form-error">{error}</p>}
        <button className="button button-primary" disabled={busy}>{busy ? 'Creating…' : 'Create workspace'}</button>
      </form>
    </div>
  </main>
}

export function AppFrame({ organization, role, view, setView, email, onLogout, unreadCount = 0, children }) {
  const canManage = managementRoles.has(role)
  const navigation = [
    { key: 'overview', label: 'Overview', glyph: '◫' },
    { key: 'inbox', label: unreadCount ? `Inbox (${unreadCount})` : 'Inbox', glyph: '✉' },
    ...(canManage ? [{ key: 'people', label: 'People', glyph: '♧' }] : []),
    ...(canManage ? [{ key: 'reports', label: 'Reports', glyph: '▤' }] : []),
    { key: 'tasks', label: 'Tasks', glyph: '✓' },
    ...(canManage ? [{ key: 'approvals', label: 'Approvals', glyph: '◎' }] : []),
  ]
  return <div className="app-frame">
    <aside className="sidebar">
      <a className="brand" href="#overview" onClick={event => { event.preventDefault(); setView('overview') }}>
        <span className="brand-mark">W</span><span>worksphere</span>
      </a>
      <div className="workspace-label">WORKSPACE</div>
      <div className="workspace-chip"><span className="workspace-avatar">{organization.name.slice(0, 1).toUpperCase()}</span><span className="workspace-name">{organization.name}</span><span className="chevron">⌄</span></div>
      <nav aria-label="Main navigation" className="main-nav">
        {navigation.map(item => <button key={item.key} className={`nav-item ${view === item.key ? 'is-active' : ''}`} aria-current={view === item.key ? 'page' : undefined} onClick={() => setView(item.key)}>
          <span className="nav-glyph" aria-hidden="true">{item.glyph}</span>{item.label}
        </button>)}
      </nav>
      <div className="sidebar-bottom"><div className="user-card"><span className="user-avatar">{email.slice(0, 1).toUpperCase()}</span><span className="user-meta"><strong>{email.split('@')[0]}</strong><small>{roleNames[role] || role}</small></span></div><button className="nav-item signout" onClick={onLogout}><span className="nav-glyph" aria-hidden="true">↗</span>Sign out</button></div>
    </aside>
    <main className="main-content">{children}</main>
  </div>
}

export function DashboardHome({ organization, role, employees, tasks, onNavigate }) {
  if (role === 'EMPLOYEE') return <EmployeeDashboard tasks={tasks} onNavigate={onNavigate} />

  const open = tasks.filter(task => !['APPROVED', 'CANCELLED'].includes(task.status)).length
  const inProgress = tasks.filter(task => ['ACCEPTED', 'IN_PROGRESS', 'REJECTED'].includes(task.status)).length
  const needsReview = tasks.filter(task => task.status === 'SUBMITTED_FOR_REVIEW').length
  const completed = tasks.filter(task => task.status === 'APPROVED').length
  const activePeople = employees.filter(employee => employee.status === 'ACTIVE').length
  const workloads = employees.filter(employee => employee.status === 'ACTIVE').map(employee => ({
    employee,
    tasks: tasks.filter(task => task.assigned_to_id === employee.id),
  })).sort((left, right) => right.tasks.length - left.tasks.length)
  return <>
    <header className="page-heading"><div><p className="eyebrow">MANAGER WORKSPACE</p><h1>Team work tracking</h1><p className="muted">Assign work and follow each employee's progress at {organization.name}.</p></div><span className="date-chip">{new Intl.DateTimeFormat(undefined, { weekday: 'long', month: 'short', day: 'numeric' }).format(new Date())}</span></header>
    <section className="metric-grid" aria-label="Workspace summary">
      <MetricCard label="Active employees" value={activePeople} detail="In your managed scope" />
      <MetricCard label="Open tasks" value={open} detail="Not yet approved or closed" />
      <MetricCard label="In progress" value={inProgress} detail="Accepted or being worked on" />
      <MetricCard label="Awaiting review" value={needsReview} detail="Submitted by employees" />
      <MetricCard label="Completed" value={completed} detail="Approved work" />
    </section>
    <section className="content-section">
      <div className="section-heading"><div><p className="eyebrow">EMPLOYEE WORKLOAD</p><h2>Employee work tracking</h2><p className="muted">See assignments and current task states for each employee.</p></div><button className="button button-primary" onClick={() => onNavigate('tasks')}>Assign work</button></div>
      {workloads.length ? <div className="workload-list">{workloads.map(({ employee, tasks: employeeTasks }) => {
        const name = employeeTasks.find(task => task.assigned_to_name)?.assigned_to_name
          || [employee.first_name, employee.last_name].filter(Boolean).join(' ')
          || employee.email
          || employee.employee_code
        const activeTasks = employeeTasks.filter(task => !['APPROVED', 'CANCELLED'].includes(task.status))
        const reviewCount = employeeTasks.filter(task => task.status === 'SUBMITTED_FOR_REVIEW').length
        const current = [...activeTasks].slice(0, 3)
        return <article className="workload-card" key={employee.id}>
          <div className="workload-heading"><div><h3>{name}</h3><p className="muted">{employee.designation || employee.employee_code}</p></div><span className="count-chip">{activeTasks.length} open</span></div>
          <div className="workload-stats"><span>{employeeTasks.filter(task => task.status === 'ASSIGNED').length} assigned</span><span>{employeeTasks.filter(task => ['ACCEPTED', 'IN_PROGRESS', 'REJECTED'].includes(task.status)).length} in progress</span><span>{reviewCount} for review</span><span>{employeeTasks.filter(task => task.status === 'APPROVED').length} complete</span></div>
          {current.length ? <ul className="workload-tasks">{current.map(task => <li key={task.id}><span>{task.title}{task.deadline && <small>Due {new Date(task.deadline).toLocaleDateString()}</small>}</span><span className={`status-pill status-${task.status.toLowerCase()}`}>{taskStatuses[task.status] || task.status}</span></li>)}</ul> : <p className="empty-workload">No work is currently assigned.</p>}
        </article>
      })}</div> : <EmptyState title="No employees in scope" detail="Employees in your managed teams will appear here." />}
    </section>
  </>
}

function MetricCard({ label, value, detail }) {
  return <article className="metric-card"><span className="metric-label">{label}</span><strong>{value}</strong><span className="metric-note">{detail}</span></article>
}

function EmployeeDashboard({ tasks, onNavigate }) {
  const assigned = tasks.filter(task => task.status === 'ASSIGNED').length
  const inProgress = tasks.filter(task => ['ACCEPTED', 'IN_PROGRESS', 'REJECTED'].includes(task.status)).length
  const awaitingReview = tasks.filter(task => task.status === 'SUBMITTED_FOR_REVIEW').length
  const completed = tasks.filter(task => task.status === 'APPROVED').length
  const recent = [...tasks].slice(0, 5)
  return <>
    <header className="page-heading"><div><p className="eyebrow">EMPLOYEE WORKSPACE</p><h1>My work</h1><p className="muted">Your assignments, progress, and completed work in one place.</p></div></header>
    <section className="metric-grid" aria-label="My task progress">
      <MetricCard label="Assigned" value={assigned} detail="Ready for you to accept" />
      <MetricCard label="In progress" value={inProgress} detail="Work you have started" />
      <MetricCard label="Awaiting review" value={awaitingReview} detail="Submitted to your manager" />
      <MetricCard label="Completed" value={completed} detail="Approved by your manager" />
    </section>
    <section className="content-section">
      <div className="section-heading"><div><p className="eyebrow">YOUR ASSIGNMENTS</p><h2>Recent tasks</h2></div><button className="text-button" onClick={() => onNavigate('tasks')}>Open tasks <span aria-hidden="true">→</span></button></div>
      {recent.length ? <ul className="task-list compact-list">{recent.map(task => <TaskSummary key={task.id} task={task} />)}</ul> : <EmptyState title="No tasks assigned yet" detail="Tasks from your manager will appear here." />}
    </section>
  </>
}

function formatDuration(seconds = 0) {
  const totalMinutes = Math.floor(seconds / 60)
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  return hours ? `${hours}h ${minutes}m` : `${minutes}m`
}

export function ReportsView({ summary, error, periodDays, onPeriodChange }) {
  if (!summary) return error ? <p role="alert" className="inline-error">{error}</p> : <LoadingState />
  return <>
    <header className="page-heading report-heading"><div><p className="eyebrow">TEAM ACTIVITY</p><h1>Reports</h1><p className="muted">Task, session, and recorded activity for the selected period.</p></div><label className="report-period">Report period<select value={periodDays} onChange={event => onPeriodChange(Number(event.target.value))}><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option></select></label></header>
    <section className="metric-grid" aria-label="Team report summary">
      <article className="metric-card"><span className="metric-label">People in scope</span><strong>{summary.people_count}</strong><span className="metric-note">Based on your access</span></article>
      <article className="metric-card"><span className="metric-label">Tasks</span><strong>{summary.total_tasks}</strong><span className="metric-note">{summary.pending_approvals} awaiting review</span></article>
      <article className="metric-card"><span className="metric-label">Active sessions</span><strong>{summary.active_sessions}</strong><span className="metric-note">Currently running</span></article>
      <article className="metric-card"><span className="metric-label">Completed session time</span><strong>{formatDuration(summary.completed_session_seconds)}</strong><span className="metric-note">Last 30 days</span></article>
    </section>
    <section className="content-section report-section"><div className="section-heading"><div><p className="eyebrow">TASK TREND</p><h2>Tasks created each day</h2></div></div>
      <ol className="task-trend" aria-label="Tasks created per day">{(summary.daily_task_counts || []).map(day => <li key={day.date}><time dateTime={day.date}>{new Date(`${day.date}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</time><progress max={Math.max(1, ...summary.daily_task_counts.map(item => item.count))} value={day.count} aria-label={`${day.date}: ${day.count} tasks`} /><strong>{day.count}</strong></li>)}</ol>
    </section>
    <section className="content-section report-section"><div className="section-heading"><div><p className="eyebrow">RECORDED INTERVALS</p><h2>Application categories</h2></div></div>
      <p className="report-note">Application time: <strong>{formatDuration(summary.application_seconds)}</strong> · Idle time: <strong>{formatDuration(summary.idle_seconds)}</strong></p>
      <ul className="report-breakdown">{Object.entries(summary.application_categories || {}).map(([category, seconds]) => <li key={category}><span>{category.replaceAll('_', ' ')}</span><strong>{formatDuration(seconds)}</strong></li>)}</ul>
      {!Object.keys(summary.application_categories || {}).length && <EmptyState title="No app activity recorded" detail="Opt-in desktop activity appears here after it syncs from active work sessions." />}
      <p className="muted report-note">Recorded app and idle intervals describe device activity. They are not a productivity score.</p>
    </section>
  </>
}

export function NotificationsView({ notifications, unreadCount, onRead, error }) {
  return <>
    <header className="page-heading"><div><p className="eyebrow">WORKSPACE UPDATES</p><h1>Inbox</h1><p className="muted">{unreadCount} unread notification{unreadCount === 1 ? '' : 's'}.</p></div></header>
    {error && <p role="alert" className="inline-error">{error}</p>}
    {notifications.length ? <ul className="task-list notification-list">{notifications.map(item => <li className="task-card notification-card" key={item.id}>
      <div className="task-card-top"><span className="priority-label">{item.kind.replaceAll('_', ' ')}</span><span className={`status-pill ${item.read_at ? 'status-approved' : 'status-assigned'}`}>{item.read_at ? 'Read' : 'Unread'}</span></div>
      <h2>{item.title}</h2><p className="task-description">{item.body}</p><time className="muted" dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
      {!item.read_at && <button className="button button-secondary" onClick={() => onRead(item.id)}>Mark as read</button>}
    </li>)}</ul> : <EmptyState title="You're all caught up" detail="Task assignment and review updates will appear here." />}
  </>
}

function TaskSummary({ task }) {
  return <li className="task-summary"><span className="task-check" aria-hidden="true">{task.status === 'APPROVED' ? '✓' : '·'}</span><span className="task-summary-title"><strong>{task.title}</strong><small>{task.assigned_to_name || 'Assigned to you'}</small></span><span className={`status-pill status-${task.status.toLowerCase()}`}>{taskStatuses[task.status] || task.status}</span></li>
}

export function TaskListView({ tasks, employees, role, onAction, onCreate, busyTask, error, success }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [employeeId, setEmployeeId] = useState('')
  const [priority, setPriority] = useState('MEDIUM')
  const [deadline, setDeadline] = useState('')
  const canCreate = managementRoles.has(role)
  return <>
    <header className="page-heading"><div><p className="eyebrow">WORK IN MOTION</p><h1>Tasks</h1><p className="muted">Clear ownership, visible progress, and a proper finish.</p></div></header>
    {canCreate && <details className="create-panel"><summary><span className="create-plus">+</span><span><strong>Assign a task</strong><small>Give the work a clear owner, priority, and due date.</small></span></summary><form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onCreate({ title, description, assigned_to_id: employeeId, priority, deadline: deadline ? new Date(deadline).toISOString() : null }); if (saved) { setTitle(''); setDescription(''); setDeadline('') } }}>
      <label>Task title<input value={title} onChange={event => setTitle(event.target.value)} required /></label>
      <label>Assignee<select value={employeeId} onChange={event => setEmployeeId(event.target.value)} required><option value="">Choose a person</option>{employees.map(employee => <option key={employee.id} value={employee.id}>{employee.first_name || employee.email} {employee.last_name || ''} · {employee.employee_code}</option>)}</select></label>
      <label>Priority<select value={priority} onChange={event => setPriority(event.target.value)}><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option></select></label>
      <label>Due date<input type="datetime-local" value={deadline} onChange={event => setDeadline(event.target.value)} /></label>
      <label className="wide-field">Description<textarea rows="2" value={description} onChange={event => setDescription(event.target.value)} /></label>
      <button className="button button-primary" disabled={!employeeId}>Assign task</button>
    </form></details>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    {tasks.length ? <ul className="task-list">{tasks.map(task => <TaskCard key={task.id} task={task} role={role} onAction={onAction} busy={busyTask === task.id} />)}</ul> : <EmptyState title="You're all caught up" detail="New assignments will show up here." />}
  </>
}

function TaskCard({ task, role, onAction, busy }) {
  const [evidence, setEvidence] = useState('')
  const [comment, setComment] = useState('')
  const employee = role === 'EMPLOYEE'
  const canReview = managementRoles.has(role) && role !== 'EMPLOYEE' && task.status === 'SUBMITTED_FOR_REVIEW'
  const canSubmit = employee && ['IN_PROGRESS', 'REJECTED'].includes(task.status)
  let action = null
  if (employee && task.status === 'ASSIGNED') action = ['accept', 'Accept task']
  if (employee && task.status === 'ACCEPTED') action = ['start', 'Start task']
  return <li className="task-card"><div className="task-card-top"><div><span className={`priority-dot priority-${task.priority.toLowerCase()}`} /> <span className="priority-label">{task.priority} PRIORITY</span></div><span className={`status-pill status-${task.status.toLowerCase()}`}>{taskStatuses[task.status] || task.status}</span></div><h2>{task.title}</h2>{task.description && <p className="task-description">{task.description}</p>}<div className="task-meta"><span>Owner <strong>{task.assigned_to_name || (employee ? 'You' : 'Assigned employee')}</strong></span>{task.deadline && <span>Due <strong>{new Date(task.deadline).toLocaleDateString()}</strong></span>}</div>
    {action && <button className="button button-secondary" disabled={busy} onClick={() => onAction(task.id, action[0])}>{busy ? 'Saving…' : action[1]}</button>}
    {canSubmit && <form className="evidence-form" onSubmit={async event => { event.preventDefault(); const saved = await onAction(task.id, 'submit', { evidence }); if (saved) setEvidence('') }}><label htmlFor={`evidence-${task.id}`}>Completion evidence</label><textarea id={`evidence-${task.id}`} value={evidence} onChange={event => setEvidence(event.target.value)} placeholder="Link a deliverable or describe what you completed" required /><button className="button button-primary" disabled={busy || !evidence.trim()}>{busy ? 'Submitting…' : 'Submit for review'}</button></form>}
    {canReview && task.latest_evidence && <section className="review-evidence"><h3>Employee completion evidence</h3><p>{task.latest_evidence}</p></section>}
    {canReview && <form className="review-form" onSubmit={event => event.preventDefault()}><label htmlFor={`comment-${task.id}`}>Review note <span>(optional)</span></label><input id={`comment-${task.id}`} value={comment} onChange={event => setComment(event.target.value)} placeholder="Add a short note" /><div className="review-actions"><button className="button button-secondary" disabled={busy} onClick={() => onAction(task.id, 'approve', { comment })}>Approve</button><button className="button button-danger" disabled={busy} onClick={() => onAction(task.id, 'reject', { comment })}>Request changes</button></div></form>}
  </li>
}

export function PeopleView({ employees, memberships = [], role, onCreate, onAddMember, error, success, busy }) {
  const [userId, setUserId] = useState('')
  const [memberEmail, setMemberEmail] = useState('')
  const [code, setCode] = useState('')
  const [designation, setDesignation] = useState('')
  const canCreate = adminRoles.has(role)
  const profiled = new Set(employees.map(employee => employee.user_id))
  const availableAccounts = memberships.filter(member => member.is_active && member.role === 'EMPLOYEE' && !profiled.has(member.user_id))
  return <>
    <header className="page-heading"><div><p className="eyebrow">YOUR TEAM</p><h1>People</h1><p className="muted">A current view of the people in this organization.</p></div><span className="count-chip">{employees.length} people</span></header>
    {canCreate && <>
      <details className="create-panel"><summary><span className="create-plus">+</span><span><strong>Add a verified account</strong><small>Add an existing WorkSphere account to this organization.</small></span></summary><form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onAddMember(memberEmail.trim()); if (saved) setMemberEmail('') }}>
        <label>Account email<input type="email" value={memberEmail} onChange={event => setMemberEmail(event.target.value)} required /></label>
        <button className="button button-secondary" disabled={busy}>Add member</button>
      </form></details>
      <details className="create-panel"><summary><span className="create-plus">+</span><span><strong>Add employee profile</strong><small>Link an active employee account to a profile.</small></span></summary><form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onCreate({ user_id: userId, employee_code: code.trim(), designation }); if (saved) { setUserId(''); setCode(''); setDesignation('') } }}>
        <label>Employee account<select value={userId} onChange={event => setUserId(event.target.value)} required><option value="">Choose an active employee account</option>{availableAccounts.map(member => <option key={member.user_id} value={member.user_id}>{member.email}</option>)}</select></label>
        <label>Employee code<input value={code} onChange={event => setCode(event.target.value)} required /></label>
        <label>Designation<input value={designation} onChange={event => setDesignation(event.target.value)} /></label>
        <button className="button button-primary" disabled={busy || !userId}>Create profile</button>
      </form></details>
    </>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    {employees.length ? <div className="table-wrap"><table><thead><tr><th scope="col">Employee</th><th scope="col">Employee code</th><th scope="col">Role</th><th scope="col">Status</th></tr></thead><tbody>{employees.map(employee => <tr key={employee.id}><td><span className="table-person"><span className="person-avatar">{(employee.first_name || employee.email || '?').slice(0, 1).toUpperCase()}</span><span><strong>{[employee.first_name, employee.last_name].filter(Boolean).join(' ') || employee.email}</strong><small>{employee.email}</small></span></span></td><td>{employee.employee_code}</td><td>{employee.designation || '—'}</td><td><span className={`status-pill status-${employee.status.toLowerCase()}`}>{employee.status === 'ACTIVE' ? 'Active' : 'Inactive'}</span></td></tr>)}</tbody></table></div> : <EmptyState title="No employee profiles yet" detail="Create profiles after adding verified accounts to your organization." />}
  </>
}

export function LoadingState() {
  return <div className="loading-state" role="status" aria-label="Loading workspace"><span /><span /><span /></div>
}

export function EmptyState({ title, detail }) {
  return <div className="empty-state"><span className="empty-mark" aria-hidden="true">↗</span><h3>{title}</h3><p>{detail}</p></div>
}
