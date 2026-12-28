import { useEffect, useState } from 'react'

const managementRoles = new Set(['COMPANY_ADMIN', 'HR_ADMIN', 'MANAGER', 'TEAM_LEAD'])
const adminRoles = new Set(['COMPANY_ADMIN', 'HR_ADMIN'])
const privateDocumentRoles = new Set(['COMPANY_ADMIN', 'HR_ADMIN', 'MANAGER', 'EMPLOYEE'])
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
  const [showPassword, setShowPassword] = useState(false)
  return <main className="login-shell">
    <section className="login-card" aria-labelledby="login-title">
      <div className="login-card-brand"><img className="brand-logo brand-logo-login" src="/innovative-ai-logo.png" alt="Innovate AI" /></div>
      <p className="eyebrow">YOUR TEAM, IN FOCUS</p>
      <h1 id="login-title">Welcome back.</h1>
      <p className="muted login-copy">Sign in to pick up where your team left off.</p>
      <form onSubmit={event => { event.preventDefault(); onSubmit(email.trim(), password) }}>
        <label htmlFor="login-email">Email address</label>
        <input id="login-email" type="email" autoComplete="username" value={email} onChange={event => setEmail(event.target.value)} required />
        <label htmlFor="login-password">Password</label>
        <div className="login-password-control">
          <input id="login-password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required />
          <button className="login-password-toggle" type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword(current => !current)}>{showPassword ? 'Hide' : 'Show'}</button>
        </div>
        {error && <p role="alert" className="form-error">{error}</p>}
        <button className="button button-primary login-submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <p className="login-footnote"><span aria-hidden="true">●</span> Secure access to your team workspace</p>
    </section>
  </main>
}

export function InvitationAcceptView({ token, onAccept }) {
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [accepted, setAccepted] = useState(false)
  const submit = async event => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await onAccept(token, password)
      setAccepted(true)
    } catch (reason) {
      setError(reason.message || 'The invitation could not be accepted.')
    } finally {
      setBusy(false)
    }
  }
  return <main className="login-shell"><div className="login-brand"><img className="brand-logo brand-logo-login" src="/innovative-ai-logo.png" alt="Innovate AI" /></div>
    <section className="login-panel"><p className="eyebrow">EMPLOYEE ONBOARDING</p>
      {accepted ? <><h1>Invitation accepted</h1><p className="muted">Your organization account is ready. Sign in to continue.</p><a className="button button-primary login-submit" href="/">Go to sign in</a></>
        : <><h1>Join your organization</h1><p className="muted">Accept the invitation sent to your email. Existing WorkSphere users can leave the password blank.</p>
          <form onSubmit={submit}>{!token && <p role="alert" className="form-error">This invitation link is missing its token.</p>}
            <label htmlFor="invitation-password">Create password <span>(new accounts only)</span></label>
            <input id="invitation-password" type="password" autoComplete="new-password" value={password} onChange={event => setPassword(event.target.value)} />
            {error && <p role="alert" className="form-error">{error}</p>}
            <button className="button button-primary login-submit" disabled={busy || !token}>{busy ? 'Accepting…' : 'Accept invitation'}</button>
          </form></>}
    </section><div className="login-side-note"><span>PEOPLE FIRST. WORK MADE CLEAR.</span><p>A clear start with your team.</p></div>
  </main>
}

export function OrganizationSetup({ onCreate, error, busy }) {
  const [name, setName] = useState('')
  const [timezone, setTimezone] = useState(Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC')
  return <main className="setup-shell">
    <div className="setup-card">
      <img className="brand-logo brand-logo-setup" src="/innovative-ai-logo.png" alt="Innovate AI" /><p className="eyebrow">YOUR WORKSPACE</p>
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
  const [menuOpen, setMenuOpen] = useState(false)
  useEffect(() => {
    if (!menuOpen) return undefined
    const previousOverflow = document.body.style.overflow
    const closeOnEscape = event => {
      if (event.key === 'Escape') setMenuOpen(false)
    }
    document.body.style.overflow = 'hidden'
    window.addEventListener('keydown', closeOnEscape)
    return () => {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', closeOnEscape)
    }
  }, [menuOpen])
  const canManage = managementRoles.has(role)
  const moduleGuide = getModuleGuide(view, role)
  const navigation = [
    { key: 'overview', label: 'Overview', glyph: '◫' },
    { key: 'projects', label: 'Projects', glyph: '◩' },
    { key: 'inbox', label: unreadCount ? `Inbox (${unreadCount})` : 'Inbox', glyph: '✉' },
    { key: 'helpdesk', label: 'Helpdesk', glyph: '?' },
    { key: 'announcements', label: 'Announcements', glyph: '!' },
    { key: 'assets', label: 'Assets', glyph: '▣' },
    ...(privateDocumentRoles.has(role) ? [{ key: 'documents', label: 'Documents', glyph: '▤' }] : []),
    { key: 'calendar', label: 'Calendar', glyph: '□' },
    ...(canManage ? [{ key: 'people', label: 'Employee', glyph: '♧' }] : []),
    ...(canManage ? [{ key: 'reports', label: 'Reports', glyph: '▤' }] : []),
    { key: 'performance', label: 'Performance', glyph: '◎' },
    ...(canManage ? [{ key: 'automation', label: 'Automation', glyph: '↻' }] : []),
    { key: 'attendance', label: 'Attendance', glyph: '◷' },
    { key: 'shifts', label: 'Shifts', glyph: '◒' },
    { key: 'timesheets', label: 'Timesheets', glyph: '▦' },
    { key: 'leave', label: 'Leave', glyph: '◴' },
    { key: 'tasks', label: 'Tasks', glyph: '✓' },
    ...(canManage ? [{ key: 'approvals', label: 'Approvals', glyph: '◎' }] : []),
  ]
  return <div className={`app-frame ${menuOpen ? 'drawer-open' : ''}`}>
    <aside className={`sidebar ${menuOpen ? 'is-open' : ''}`}>
      <div className="sidebar-header">
        <a className="brand" href="#overview" onClick={event => { event.preventDefault(); setMenuOpen(false); setView('overview') }}>
          <img className="brand-logo" src="/innovative-ai-logo.png" alt="Innovate AI" />
        </a>
        <button
          className="mobile-menu-toggle"
          type="button"
          aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
          aria-expanded={menuOpen}
          aria-controls="workspace-navigation"
          onClick={() => setMenuOpen(open => !open)}
        >
          <span className="mobile-menu-glyph" aria-hidden="true">{menuOpen ? '×' : '☰'}</span>
        </button>
      </div>
      <div className="workspace-label">WORKSPACE</div>
      <div className="workspace-chip"><span className="workspace-avatar">{organization.name.slice(0, 1).toUpperCase()}</span><span className="workspace-name">{organization.name}</span><span className="chevron">⌄</span></div>
      <nav id="workspace-navigation" aria-label="Main navigation" className={`main-nav ${menuOpen ? 'menu-open' : ''}`}>
        {navigation.map(item => <button key={item.key} className={`nav-item ${view === item.key ? 'is-active' : ''}`} aria-current={view === item.key ? 'page' : undefined} onClick={() => { setMenuOpen(false); setView(item.key) }}>
          <span className="nav-glyph" aria-hidden="true">{item.glyph}</span>{item.label}
        </button>)}
      </nav>
      <div className="sidebar-bottom"><div className="user-card"><span className="user-avatar">{email.slice(0, 1).toUpperCase()}</span><span className="user-meta"><strong>{email.split('@')[0]}</strong><small>{roleNames[role] || role}</small></span></div><button className="nav-item signout" onClick={onLogout}><span className="nav-glyph" aria-hidden="true">↗</span>Sign out</button></div>
    </aside>
    {menuOpen && <button className="drawer-scrim" type="button" aria-label="Close navigation menu" onClick={() => setMenuOpen(false)} />}
    <main className="main-content">
      <section className={`module-guide module-guide-${view}`} aria-label="Module guide" aria-live="polite">
        <div className="module-guide-copy">
          <p className="eyebrow">{moduleGuide.title.toUpperCase()}</p>
          <h2>What you can do</h2>
          <p>{moduleGuide.description}</p>
        </div>
        <button className="button button-secondary module-guide-action" onClick={() => setView(moduleGuide.nextView)}>
          {moduleGuide.actionLabel}<span aria-hidden="true">→</span>
        </button>
      </section>
      <div className="page-content">{children}</div>
    </main>
  </div>
}

function getModuleGuide(view, role) {
  const manager = managementRoles.has(role)
  const guides = {
    overview: {
      title: 'Overview',
      description: manager
        ? 'See team workload, active work, and tasks waiting for review.'
        : 'See your assigned work and what needs your attention.',
      nextView: 'tasks',
      actionLabel: manager ? 'Review team tasks' : 'View my tasks',
    },
    projects: {
      title: 'Projects',
      description: manager
        ? 'Organize team work by project and track dates and progress.'
        : 'View active projects and their deadlines.',
      nextView: 'tasks',
      actionLabel: 'View project tasks',
    },
    inbox: {
      title: 'Inbox',
      description: 'See updates about assigned, submitted, and approved work.',
      nextView: 'tasks',
      actionLabel: 'Open tasks',
    },
    helpdesk: {
      title: 'Helpdesk',
      description: manager
        ? 'Review team requests, reply, and update their status.'
        : 'Contact your manager or HR and follow their replies.',
      nextView: 'inbox',
      actionLabel: 'Open inbox',
    },
    announcements: {
      title: 'Announcements',
      description: manager
        ? 'Share updates with everyone in your organization.'
        : 'Read updates from your organization.',
      nextView: 'calendar',
      actionLabel: 'Open team calendar',
    },
    assets: {
      title: 'Assets',
      description: manager
        ? 'Track equipment and who it is assigned to.'
        : 'See the equipment assigned to you.',
      nextView: manager ? 'people' : 'overview',
      actionLabel: manager ? 'Open employee directory' : 'Back to overview',
    },
    documents: {
      title: 'Documents',
      description: adminRoles.has(role)
        ? 'Manage private employee files. Managers do not have access.'
        : 'Upload and manage your private files.',
      nextView: 'tasks',
      actionLabel: 'Open tasks',
    },
    calendar: {
      title: 'Calendar',
      description: manager
        ? 'Schedule events and view your teams’ calendars.'
        : 'View events shared with your teams.',
      nextView: 'tasks',
      actionLabel: 'Open tasks',
    },
    performance: {
      title: 'Performance',
      description: manager ? 'Set team goals, follow progress, and share review feedback.' : 'Track your goals and read your reviews.',
      nextView: 'tasks',
      actionLabel: 'Open tasks',
    },
    leave: { title: 'Leave', description: manager ? 'Review team leave requests and approved dates.' : 'Request time off and check your leave balance.', nextView: 'calendar', actionLabel: 'View calendar' },
    timesheets: { title: 'Timesheets', description: manager ? 'Review and approve employee timesheets.' : 'Record your work hours and submit them for review.', nextView: 'tasks', actionLabel: 'View tasks' },
    shifts: { title: 'Shifts', description: manager ? 'Set work schedules for your team.' : 'Check your assigned work schedule.', nextView: 'attendance', actionLabel: 'View attendance' },
    attendance: {
      title: 'Attendance',
      description: manager
        ? 'Review team attendance and record your own workday.'
        : 'Clock in and out to record your workday.',
      nextView: 'tasks',
      actionLabel: 'Open tasks',
    },
    people: {
      title: 'People',
      description: role === 'MANAGER'
        ? 'Add verified employees and manage their team profiles.'
        : adminRoles.has(role)
          ? 'Manage employee profiles and team membership.'
          : 'View employee profiles in your managed teams.',
      nextView: 'tasks',
      actionLabel: 'View tasks',
    },
    reports: {
      title: 'Reports',
      description: 'Review task totals and work trends for your access scope.',
      nextView: 'tasks',
      actionLabel: 'See task workflow',
    },
    automation: {
      title: 'Automation',
      description: 'Create notification rules and review their results.',
      nextView: 'tasks',
      actionLabel: 'Review task workflow',
    },
    tasks: {
      title: 'Tasks',
      description: manager
        ? 'Assign work, set a due date, and track progress.'
        : 'Start assigned work, submit proof, and follow the review.',
      nextView: manager ? 'approvals' : 'inbox',
      actionLabel: manager ? 'Open approvals' : 'Open inbox',
    },
    approvals: {
      title: 'Approvals',
      description: 'Review submitted work, approve it, or request changes.',
      nextView: 'tasks',
      actionLabel: 'Back to tasks',
    },
  }
  return guides[view] || guides.overview
}

export function AutomationView({ rules, executions, teams, role, onCreate, onToggle, onDelete, onRetry, busy, error, success }) {
  const [name, setName] = useState('')
  const [teamId, setTeamId] = useState('')
  const [trigger, setTrigger] = useState('TASK_SUBMITTED')
  const [recipient, setRecipient] = useState('EMPLOYEE')
  const [action, setAction] = useState('IN_APP')
  const [message, setMessage] = useState('')
  const [leadTimeHours, setLeadTimeHours] = useState('24')
  const [repeatEveryHours, setRepeatEveryHours] = useState('24')
  const managerMustChooseTeam = ['MANAGER', 'TEAM_LEAD'].includes(role)
  const triggerLabels = {
    TASK_ASSIGNED: 'Task assigned', TASK_STARTED: 'Task started', TASK_SUBMITTED: 'Task submitted', TASK_APPROVED: 'Task approved',
    TASK_REJECTED: 'Changes requested', TASK_DEADLINE_APPROACHING: 'Deadline approaching', TASK_OVERDUE: 'Task overdue',
    ONBOARDING_STARTED: 'Employee onboarding started', ONBOARDING_COMPLETED: 'Employee onboarding completed',
    EMPLOYEE_OFFBOARDED: 'Employee offboarded', LEAVE_REQUESTED: 'Leave requested', LEAVE_APPROVED: 'Leave approved',
    LEAVE_REJECTED: 'Leave rejected', DOCUMENT_UPLOADED: 'Employee document uploaded', ASSET_ASSIGNED: 'Asset assigned',
  }
  return <>
    <header className="page-heading"><div><p className="eyebrow">WORKFLOW RULES</p><h1>Automation</h1><p className="muted">Notify employees or responsible managers about task, leave, onboarding, document and asset events. Rules never approve or change work.</p></div></header>
    <section className="report-panel automation-builder" aria-labelledby="automation-builder-title">
      <div className="section-heading"><div><h2 id="automation-builder-title">Create a rule</h2><p>Choose an event and who receives the notification.</p></div></div>
      <form className="task-filter-panel automation-form" onSubmit={event => {
        event.preventDefault()
        onCreate({
          name: name.trim(), team_id: teamId || null, trigger, recipient, action, message: message.trim(), is_enabled: true,
          lead_time_hours: Number(leadTimeHours), repeat_every_hours: Number(repeatEveryHours),
        })
          .then(created => { if (created) { setName(''); setMessage('') } })
      }}>
        <label>Rule name<input aria-label="Rule name" value={name} maxLength="100" onChange={event => setName(event.target.value)} required /></label>
        <label>Team<select aria-label="Team" value={teamId} onChange={event => setTeamId(event.target.value)} required={managerMustChooseTeam}><option value="">{managerMustChooseTeam ? 'Choose a managed team' : 'All teams'}</option>{teams.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}</select></label>
        <label>When this happens<select aria-label="When this happens" value={trigger} onChange={event => setTrigger(event.target.value)}>{Object.entries(triggerLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Notify<select aria-label="Notify" value={recipient} onChange={event => setRecipient(event.target.value)}><option value="EMPLOYEE">Assigned employee</option><option value="MANAGER">Responsible managers</option></select></label>
        <label>Action<select aria-label="Action" value={action} onChange={event => setAction(event.target.value)}><option value="IN_APP">In-app notification</option><option value="EMAIL">Email</option><option value="IN_APP_AND_EMAIL">In-app notification and email</option></select></label>
        {trigger === 'TASK_DEADLINE_APPROACHING' && <label>Notify before deadline (hours)<input aria-label="Notify before deadline in hours" type="number" min="1" max="720" step="1" value={leadTimeHours} onChange={event => setLeadTimeHours(event.target.value)} required /></label>}
        {trigger === 'TASK_OVERDUE' && <label>Repeat overdue reminder every (hours)<input aria-label="Repeat overdue reminder every hours" type="number" min="1" max="720" step="1" value={repeatEveryHours} onChange={event => setRepeatEveryHours(event.target.value)} required /></label>}
        <label className="wide-field">Message<input aria-label="Message" value={message} maxLength="240" onChange={event => setMessage(event.target.value)} required /></label>
        <button className="button button-primary" disabled={busy || !name.trim() || !message.trim() || (managerMustChooseTeam && !teamId)}>Save automation rule</button>
      </form>
      {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    </section>
    <section className="report-panel" aria-labelledby="automation-rules-title"><div className="section-heading"><div><h2 id="automation-rules-title">Rules</h2><p>{rules.length} configured</p></div></div>
      {rules.length ? <ul className="automation-rule-list">{rules.map(rule => <li className="automation-rule-card" key={rule.id}><div><div className="automation-rule-title"><h3>{rule.name}</h3><span className={`status-pill ${rule.is_enabled ? 'status-active' : 'status-cancelled'}`}>{rule.is_enabled ? 'Enabled' : 'Paused'}</span></div><p>{triggerLabels[rule.trigger] || rule.trigger} · {rule.recipient === 'EMPLOYEE' ? 'Employee' : 'Responsible managers'} · {rule.action === 'EMAIL' ? 'Email' : rule.action === 'IN_APP_AND_EMAIL' ? 'In-app and email' : 'In-app'} · {rule.team_name || 'All teams'}</p>{rule.trigger === 'TASK_DEADLINE_APPROACHING' && <small>Notify within {rule.lead_time_hours} hours of the deadline.</small>}{rule.trigger === 'TASK_OVERDUE' && <small>Repeat every {rule.repeat_every_hours} overdue hours.</small>}<small>{rule.message}</small></div><div className="automation-rule-actions"><button className="button button-secondary" disabled={busy} onClick={() => onToggle(rule)}>{rule.is_enabled ? 'Pause' : 'Enable'}</button><button className="button button-secondary" disabled={busy} onClick={() => onDelete(rule)}>Archive</button></div></li>)}</ul> : <EmptyState title="No automation rules yet" detail="Create a task, leave, onboarding, document, or asset rule above. Only enabled rules run." />}
    </section>
    <section className="report-panel" aria-labelledby="automation-history-title"><div className="section-heading"><div><h2 id="automation-history-title">Execution history</h2><p>Every matching event is recorded once.</p></div></div>
      {executions.length ? <ul className="automation-rule-list">{executions.map(execution => <li className="automation-rule-card" key={execution.id}><div><div className="automation-rule-title"><h3>{execution.rule_name}</h3><span className={`status-pill ${execution.status === 'SUCCEEDED' ? 'status-approved' : 'status-rejected'}`}>{execution.status === 'SUCCEEDED' ? 'Succeeded' : 'Failed'}</span></div><p>{execution.task_title || execution.event_label || 'Workflow event'} · {execution.recipient_count} recipient{execution.recipient_count === 1 ? '' : 's'} · attempt {execution.attempts}</p>{execution.error && <small className="inline-error">{execution.error}</small>}</div>{execution.status === 'FAILED' && <button className="button button-secondary" disabled={busy} onClick={() => onRetry(execution)}>Retry</button>}</li>)}</ul> : <EmptyState title="No executions yet" detail="Results appear here when a matching event runs." />}
    </section>
  </>
}

export function DashboardHome({ organization, role, employees, tasks, onNavigate }) {
  if (role === 'EMPLOYEE') return <EmployeeDashboard tasks={tasks} onNavigate={onNavigate} />

  return <ManagerDashboard organization={organization} employees={employees} tasks={tasks} onNavigate={onNavigate} />
}

function ManagerDashboard({ organization, employees, tasks, onNavigate }) {
  const open = tasks.filter(task => !['APPROVED', 'CANCELLED'].includes(task.status)).length
  const inProgress = tasks.filter(task => ['ACCEPTED', 'IN_PROGRESS', 'REJECTED'].includes(task.status)).length
  const needsReview = tasks.filter(task => task.status === 'SUBMITTED_FOR_REVIEW').length
  const completed = tasks.filter(task => task.status === 'APPROVED').length
  const activePeople = employees.filter(employee => employee.status === 'ACTIVE').length
  const workloads = employees.filter(employee => employee.status === 'ACTIVE').map(employee => ({
    employee,
    tasks: tasks.filter(task => task.assigned_to_id === employee.id)
      .sort((left, right) => new Date(right.updated_at || right.created_at || 0) - new Date(left.updated_at || left.created_at || 0)),
  })).sort((left, right) => right.tasks.length - left.tasks.length)
  const reviewTasks = tasks.filter(task => task.status === 'SUBMITTED_FOR_REVIEW')
    .sort((left, right) => new Date(right.updated_at || 0) - new Date(left.updated_at || 0))
    .slice(0, 4)
  const currentTime = Date.now()
  const dueSoonTasks = tasks.filter(task => {
    if (!task.deadline || ['APPROVED', 'CANCELLED'].includes(task.status)) return false
    const dueTime = new Date(task.deadline).getTime()
    return Number.isFinite(dueTime) && dueTime <= currentTime + 7 * 24 * 60 * 60 * 1000
  }).sort((left, right) => new Date(left.deadline) - new Date(right.deadline)).slice(0, 4)
  const employeeName = employee => [employee.first_name, employee.last_name].filter(Boolean).join(' ')
    || employee.email
    || employee.employee_code
  const employeeForTask = task => employees.find(employee => employee.id === task.assigned_to_id)
  const formatDueDate = value => new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(new Date(value))
  const taskProgressLabel = task => taskStatuses[task.status] || task.status

  return <>
    <header className="page-heading manager-overview-heading"><div><p className="eyebrow">TEAM OVERVIEW</p><h1>Good {new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 17 ? 'afternoon' : 'evening'}.</h1><p className="muted">Here’s the work picture at {organization.name}.</p></div><button className="button button-primary" onClick={() => onNavigate('tasks')}><span aria-hidden="true">＋</span> Assign work</button></header>
    <section className="metric-grid overview-metrics" aria-label="Workspace summary">
      <MetricCard label="Active people" value={activePeople} detail="In your team scope" />
      <MetricCard label="Open tasks" value={open} detail="Not yet completed" />
      <MetricCard label="In progress" value={inProgress} detail="Being worked on" />
      <MetricCard label="Needs review" value={needsReview} detail="Submitted by employees" />
    </section>
    <div className="overview-grid">
      <section className="overview-panel overview-people-panel" aria-labelledby="overview-people-title">
        <div className="overview-panel-heading"><div><p className="eyebrow">TEAM WORKLOAD</p><h2 id="overview-people-title">Employee work</h2><p className="muted">Progress and current assignments by person.</p></div><button className="text-button" onClick={() => onNavigate('people')}>View people <span aria-hidden="true">→</span></button></div>
        {workloads.length ? <div className="overview-employee-list">{workloads.map(({ employee, tasks: employeeTasks }) => {
        const name = employeeTasks.find(task => task.assigned_to_name)?.assigned_to_name || employeeName(employee)
        const activeTasks = employeeTasks.filter(task => !['APPROVED', 'CANCELLED'].includes(task.status))
        const reviewCount = employeeTasks.filter(task => task.status === 'SUBMITTED_FOR_REVIEW').length
        const completedTasks = employeeTasks.filter(task => task.status === 'APPROVED').length
        const progress = employeeTasks.length ? Math.round(completedTasks / employeeTasks.length * 100) : 0
        const current = activeTasks[0]
        const initials = name.split(/[\s@._-]+/).filter(Boolean).slice(0, 2).map(part => part[0]).join('').toUpperCase()
        return <article className="overview-employee-row" key={employee.id}>
          <span className="overview-person-avatar" aria-hidden="true">{initials || '?'}</span>
          <div className="overview-person-main"><div className="overview-person-title"><strong>{name}</strong><span>{employee.designation || employee.employee_code}</span></div>
            {current ? <><p className="overview-current-task" title={current.title}>{current.title}</p><div className="overview-progress-track" role="progressbar" aria-label={`${name} approved task progress`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={progress}><span style={{ width: `${progress}%` }} /></div></> : <p className="overview-current-task overview-no-current">No open work assigned</p>}
          </div>
          <div className="overview-person-counts"><strong>{activeTasks.length}</strong><span>open</span></div>
          <span className="overview-review-count">{reviewCount ? `${reviewCount} to review` : `${completedTasks} done`}</span>
        </article>
      })}</div> : <EmptyState title="No employees in scope" detail="Employees in your managed teams will appear here." />}
      </section>

      <aside className="overview-side-column" aria-label="Task follow-up">
        <section className="overview-panel overview-review-panel" aria-labelledby="overview-review-title">
          <div className="overview-panel-heading"><div><p className="eyebrow">NEXT ACTION</p><h2 id="overview-review-title">Needs review</h2></div><span className="overview-panel-count">{needsReview}</span></div>
          {reviewTasks.length ? <ul className="overview-task-list">{reviewTasks.map(task => <li key={task.id}><span className="overview-task-marker review-marker" aria-hidden="true">↗</span><div><strong>{task.title}</strong><small>{task.assigned_to_name || (employeeForTask(task) ? employeeName(employeeForTask(task)) : 'Employee')} · Submitted for review</small></div></li>)}</ul> : <p className="overview-empty-copy">Nothing is waiting for review.</p>}
          <button className="overview-panel-link" onClick={() => onNavigate('approvals')}>Open approvals <span aria-hidden="true">→</span></button>
        </section>
        <section className="overview-panel overview-due-panel" aria-labelledby="overview-due-title">
          <div className="overview-panel-heading"><div><p className="eyebrow">UP NEXT</p><h2 id="overview-due-title">Deadlines</h2></div><span className="overview-panel-count">{dueSoonTasks.length}</span></div>
          {dueSoonTasks.length ? <ul className="overview-task-list">{dueSoonTasks.map(task => {
            const overdue = new Date(task.deadline).getTime() < currentTime
            const assignee = task.assigned_to_name || (employeeForTask(task) ? employeeName(employeeForTask(task)) : 'Employee')
            return <li key={task.id}><span className={`overview-task-marker ${overdue ? 'overdue-marker' : ''}`} aria-hidden="true">{overdue ? '!' : '⌁'}</span><div><strong>{task.title}</strong><small>{assignee} · {overdue ? 'Overdue' : `Due ${formatDueDate(task.deadline)}`}</small></div><span className="status-pill">{taskProgressLabel(task)}</span></li>
          })}</ul> : <p className="overview-empty-copy">No upcoming or overdue deadlines.</p>}
          <button className="overview-panel-link" onClick={() => onNavigate('tasks')}>View all tasks <span aria-hidden="true">→</span></button>
        </section>
      </aside>
      <section className="overview-summary-strip" aria-label="Task completion summary"><span><strong>{completed}</strong> approved tasks</span><span><strong>{tasks.length}</strong> total tasks in this view</span><button className="text-button" onClick={() => onNavigate('reports')}>View work report <span aria-hidden="true">→</span></button></section>
    </div>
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

export function ReportsView({ summary, error, periodDays, onPeriodChange, exportHref, excelExportHref, pdfExportHref, filters = {}, departments = [], teams = [], employees = [], projects = [], onFilterChange }) {
  const customRangeIncomplete = periodDays === 'CUSTOM' && (!filters.start_date || !filters.end_date)
  return <>
    <header className="page-heading report-heading"><div><p className="eyebrow">TEAM WORK</p><h1>Reports</h1><p className="muted">Task volume, approval delivery and current overdue work for the selected scope.</p></div><div className="report-actions">
      {customRangeIncomplete ? <><button className="button button-secondary" disabled>Download CSV</button><button className="button button-secondary" disabled>Download Excel</button><button className="button button-secondary" disabled>Download PDF</button></> : <><a className="button button-secondary" href={exportHref} download>Download CSV</a><a className="button button-secondary" href={excelExportHref} download>Download Excel</a><a className="button button-secondary" href={pdfExportHref} download>Download PDF</a></>}
      <label className="report-period">Report period<select value={periodDays} onChange={event => onPeriodChange(event.target.value === 'CUSTOM' ? 'CUSTOM' : Number(event.target.value))}><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option><option value="CUSTOM">Custom range</option></select></label>
    </div></header>
    <section className="report-filters" aria-label="Report filters">
      <label>Start date<input aria-label="Start date" type="date" disabled={periodDays !== 'CUSTOM'} value={filters.start_date || ''} onChange={event => onFilterChange('start_date', event.target.value)} /></label>
      <label>End date<input aria-label="End date" type="date" disabled={periodDays !== 'CUSTOM'} value={filters.end_date || ''} onChange={event => onFilterChange('end_date', event.target.value)} /></label>
      <label>Department<select aria-label="Department filter" value={filters.department_id || ''} onChange={event => onFilterChange('department_id', event.target.value)}><option value="">All departments</option>{departments.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Team<select aria-label="Team filter" value={filters.team_id || ''} onChange={event => onFilterChange('team_id', event.target.value)}><option value="">All teams</option>{teams.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Employee<select aria-label="Employee filter" value={filters.employee_id || ''} onChange={event => onFilterChange('employee_id', event.target.value)}><option value="">All employees</option>{employees.map(item => <option key={item.id} value={item.id}>{item.employee_code} — {item.first_name || item.email}</option>)}</select></label>
      <label>Project<select aria-label="Project filter" value={filters.project_id || ''} onChange={event => onFilterChange('project_id', event.target.value)}><option value="">All projects</option>{projects.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Task status<select aria-label="Task status filter" value={filters.task_status || ''} onChange={event => onFilterChange('task_status', event.target.value)}><option value="">All statuses</option>{Object.entries({ ASSIGNED: 'Assigned', ACCEPTED: 'Accepted', IN_PROGRESS: 'In progress', SUBMITTED_FOR_REVIEW: 'Submitted for review', APPROVED: 'Approved', REJECTED: 'Rejected', CANCELLED: 'Cancelled' }).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
    </section>
    {periodDays === 'CUSTOM' && !filters.start_date && !filters.end_date && <p role="status" className="muted report-hint">Choose both dates to load a custom report.</p>}
    {customRangeIncomplete && Boolean(filters.start_date || filters.end_date) && <p role="alert" className="inline-error">Choose both dates to load the custom report.</p>}
    {!summary ? customRangeIncomplete ? null : error ? <p role="alert" className="inline-error">{error}</p> : <LoadingState /> : <>
      <section className="metric-grid" aria-label="Team report summary">
        <article className="metric-card"><span className="metric-label">Employees in scope</span><strong>{summary.people_count}</strong><span className="metric-note">Based on your access</span></article>
        <article className="metric-card"><span className="metric-label">Tasks</span><strong>{summary.total_tasks}</strong><span className="metric-note">{summary.pending_approvals} awaiting review</span></article>
        <article className="metric-card"><span className="metric-label">Overdue tasks</span><strong>{summary.overdue_task_count ?? 0}</strong><span className="metric-note">Open work past its deadline</span></article>
        <article className="metric-card"><span className="metric-label">Approved in period</span><strong>{summary.completed_task_count ?? 0}</strong><span className="metric-note">Manager-approved tasks</span></article>
        <article className="metric-card"><span className="metric-label">On-time approvals</span><strong>{summary.on_time_completion_rate == null ? '—' : `${summary.on_time_completion_rate}%`}</strong><span className="metric-note">{summary.on_time_completion_rate == null ? 'No approved tasks with deadlines' : `${summary.on_time_completion_count} of approved tasks with deadlines`}</span></article>
        <article className="metric-card"><span className="metric-label">Avg review turnaround</span><strong>{summary.average_review_turnaround_hours == null ? '—' : `${summary.average_review_turnaround_hours}h`}</strong><span className="metric-note">{summary.review_decision_count || 0} approve/reject decisions</span></article>
        <article className="metric-card"><span className="metric-label">Rework requests</span><strong>{summary.rework_count ?? 0}</strong><span className="metric-note">Tasks returned for changes in this period</span></article>
      </section>
      <section className="content-section report-section"><div className="section-heading"><div><p className="eyebrow">COMPLETION TREND</p><h2>Tasks approved each day</h2></div></div>
        <ol className="task-trend" tabIndex="0" aria-label="Tasks approved per day">{(summary.daily_completed_task_counts || []).map(day => <li key={day.date}><time dateTime={day.date}>{new Date(`${day.date}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</time><progress max={Math.max(1, ...(summary.daily_completed_task_counts || []).map(item => item.count))} value={day.count} aria-label={`${day.date}: ${day.count} approved tasks`} /><strong>{day.count}</strong></li>)}</ol>
      </section>
      <section className="content-section report-section"><div className="section-heading"><div><p className="eyebrow">TASK TREND</p><h2>Tasks created each day</h2></div></div>
        <ol className="task-trend" tabIndex="0" aria-label="Tasks created per day">{(summary.daily_task_counts || []).map(day => <li key={day.date}><time dateTime={day.date}>{new Date(`${day.date}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</time><progress max={Math.max(1, ...summary.daily_task_counts.map(item => item.count))} value={day.count} aria-label={`${day.date}: ${day.count} tasks`} /><strong>{day.count}</strong></li>)}</ol>
      </section>
    </>}
  </>
}

export function ProjectsView({ projects, teams, role, onCreate, onMilestoneCreate, onMilestoneStatus, error, success, busy }) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [teamId, setTeamId] = useState('')
  const [status, setStatus] = useState('PLANNED')
  const [startDate, setStartDate] = useState('')
  const [dueDate, setDueDate] = useState('')
  const canCreate = managementRoles.has(role)
  const projectStatuses = { PLANNED: 'Planned', ACTIVE: 'Active', ON_HOLD: 'On hold', COMPLETED: 'Completed', CANCELLED: 'Cancelled' }

  return <>
    <header className="page-heading"><div><p className="eyebrow">TEAM DELIVERY</p><h1>Projects</h1><p className="muted">Keep a team’s related work, owner group, dates and status together.</p></div><span className="count-chip">{projects.length} projects</span></header>
    {canCreate && <details className="create-panel"><summary><span className="create-plus">+</span><span><strong>Create project</strong><small>Choose one of your teams and set the project outcome and dates.</small></span></summary><form className="create-form" onSubmit={async event => {
      event.preventDefault()
      const created = await onCreate({
        name: name.trim(), description, team_id: teamId, status,
        start_date: startDate || null, due_date: dueDate || null,
      })
      if (created) { setName(''); setDescription(''); setStartDate(''); setDueDate('') }
    }}>
      <label>Project name<input value={name} onChange={event => setName(event.target.value)} required /></label>
      <label>Team<select value={teamId} onChange={event => setTeamId(event.target.value)} required><option value="">Choose a team</option>{teams.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}</select></label>
      <label>Project status<select value={status} onChange={event => setStatus(event.target.value)}>{Object.entries(projectStatuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Start date<input type="date" value={startDate} onChange={event => setStartDate(event.target.value)} /></label>
      <label>Due date<input type="date" value={dueDate} onChange={event => setDueDate(event.target.value)} /></label>
      <label className="wide-field">Description<textarea rows="2" value={description} onChange={event => setDescription(event.target.value)} /></label>
      <button className="button button-primary" disabled={busy || !teamId}>Create project</button>
    </form></details>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    {projects.length ? <ul className="project-list">{projects.map(project => <ProjectCard key={project.id} project={project} canManage={canCreate} busy={busy} onMilestoneCreate={onMilestoneCreate} onMilestoneStatus={onMilestoneStatus} />)}</ul> : <EmptyState title="No projects yet" detail={canCreate ? 'Create a project for one of your teams to group related work and dates.' : 'Projects for your teams will appear here when a manager creates them.'} />}
  </>
}

const milestoneStatuses = { PLANNED: 'Planned', IN_PROGRESS: 'In progress', COMPLETED: 'Completed', CANCELLED: 'Cancelled' }

export function PerformanceView({ role, employees = [], reviews = [], goals = [], onReviewCreate, onReviewAction, onGoalCreate, onGoalUpdate, busy, error, success }) {
  const canReview = managementRoles.has(role)
  const [employeeId, setEmployeeId] = useState(role === 'EMPLOYEE' ? employees[0]?.id || '' : '')
  const [periodStart, setPeriodStart] = useState('')
  const [periodEnd, setPeriodEnd] = useState('')
  const [rating, setRating] = useState('')
  const [summary, setSummary] = useState('')
  const [strengths, setStrengths] = useState('')
  const [developmentAreas, setDevelopmentAreas] = useState('')
  const [goalTitle, setGoalTitle] = useState('')
  const [goalDescription, setGoalDescription] = useState('')
  const [goalStart, setGoalStart] = useState('')
  const [goalDue, setGoalDue] = useState('')
  const [goalEmployeeId, setGoalEmployeeId] = useState(role === 'EMPLOYEE' ? employees[0]?.id || '' : '')
  const [progress, setProgress] = useState({})

  return <>
    <header className="page-heading"><div><p className="eyebrow">GROWTH AND FEEDBACK</p><h1>Performance</h1><p className="muted">Set measurable goals and share review feedback with clear acknowledgement.</p></div><span className="count-chip">{goals.length} goals · {reviews.length} reviews</span></header>
    {canReview && <section className="report-panel"><h2>Write a review</h2><p className="muted">Reviews stay private to HR, the employee’s management scope and the employee after sharing.</p>
      <form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onReviewCreate({ employee_id: employeeId, period_start: periodStart, period_end: periodEnd, rating: rating || null, summary: summary.trim(), strengths: strengths.trim(), development_areas: developmentAreas.trim() }); if (saved) { setPeriodStart(''); setPeriodEnd(''); setRating(''); setSummary(''); setStrengths(''); setDevelopmentAreas('') } }}>
        <label>Review employee<select aria-label="Review employee" value={employeeId} onChange={event => setEmployeeId(event.target.value)} required><option value="">Choose employee</option>{employees.map(item => <option key={item.id} value={item.id}>{item.first_name || item.email} · {item.employee_code}</option>)}</select></label>
        <label>Review period starts<input aria-label="Review period starts" type="date" value={periodStart} onChange={event => setPeriodStart(event.target.value)} required /></label>
        <label>Review period ends<input aria-label="Review period ends" type="date" value={periodEnd} onChange={event => setPeriodEnd(event.target.value)} required /></label>
        <label>Rating (optional)<select aria-label="Review rating" value={rating} onChange={event => setRating(event.target.value)}><option value="">No rating</option>{[1, 2, 3, 4, 5].map(value => <option key={value} value={value}>{value} / 5</option>)}</select></label>
        <label className="wide-field">Summary<input aria-label="Review summary" value={summary} onChange={event => setSummary(event.target.value)} maxLength={500} required /></label>
        <label className="wide-field">Strengths<textarea aria-label="Review strengths" value={strengths} onChange={event => setStrengths(event.target.value)} rows="2" /></label>
        <label className="wide-field">Development areas<textarea aria-label="Review development areas" value={developmentAreas} onChange={event => setDevelopmentAreas(event.target.value)} rows="2" /></label>
        <button className="button button-primary" disabled={busy || !employeeId}>Save review draft</button>
      </form>
    </section>}
    {canReview && <section className="report-panel"><h2>Create a goal</h2><form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onGoalCreate({ employee_id: goalEmployeeId, title: goalTitle.trim(), description: goalDescription.trim(), start_date: goalStart, due_date: goalDue }); if (saved) { setGoalTitle(''); setGoalDescription(''); setGoalStart(''); setGoalDue('') } }}>
      <label>Goal employee<select aria-label="Goal employee" value={goalEmployeeId} onChange={event => setGoalEmployeeId(event.target.value)} required><option value="">Choose employee</option>{employees.map(item => <option key={item.id} value={item.id}>{item.first_name || item.email} · {item.employee_code}</option>)}</select></label>
      <label>Goal title<input aria-label="Goal title" value={goalTitle} onChange={event => setGoalTitle(event.target.value)} maxLength={180} required /></label>
      <label>Starts<input aria-label="Goal starts" type="date" value={goalStart} onChange={event => setGoalStart(event.target.value)} required /></label>
      <label>Due<input aria-label="Goal due" type="date" value={goalDue} onChange={event => setGoalDue(event.target.value)} required /></label>
      <label className="wide-field">Description<textarea aria-label="Goal description" value={goalDescription} onChange={event => setGoalDescription(event.target.value)} rows="2" /></label>
      <button className="button button-secondary" disabled={busy || !goalEmployeeId}>Create goal</button>
    </form></section>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    <section className="report-panel"><h2>Goals</h2>{goals.length ? <ul className="performance-list">{goals.map(goal => <li className="task-card" key={goal.id}><div className="task-card-top"><span className="priority-label">{goal.employee_name}</span><span className={`status-pill status-${goal.status.toLowerCase()}`}>{goal.status}</span></div><h3>{goal.title}</h3>{goal.description && <p className="task-description">{goal.description}</p>}<p className="muted">{goal.start_date} to {goal.due_date}</p><label>Progress: {progress[goal.id] ?? goal.progress}%<input aria-label={`Goal progress ${goal.title}`} type="range" min="0" max="100" step="5" value={progress[goal.id] ?? goal.progress} onChange={event => setProgress(current => ({ ...current, [goal.id]: Number(event.target.value) }))} /></label><button className="button button-secondary" disabled={busy || (progress[goal.id] ?? goal.progress) === goal.progress} onClick={() => onGoalUpdate(goal.id, { progress: progress[goal.id] ?? goal.progress })}>Save progress</button></li>)}</ul> : <p className="muted">No goals are visible in your scope.</p>}</section>
    <section className="report-panel"><h2>Reviews</h2>{reviews.length ? <ul className="performance-list">{reviews.map(review => <li className="task-card" key={review.id}><div className="task-card-top"><span className="priority-label">{review.employee_name} · {review.period_start} to {review.period_end}</span><span className={`status-pill status-${review.status.toLowerCase()}`}>{review.status}</span></div><h3>{review.summary}</h3>{review.rating != null && <p className="muted">Rating: {review.rating} / 5</p>}{review.strengths && <p><strong>Strengths:</strong> {review.strengths}</p>}{review.development_areas && <p><strong>Development areas:</strong> {review.development_areas}</p>}{canReview && review.status === 'DRAFT' && <button className="button button-secondary" disabled={busy} onClick={() => onReviewAction(review.id, 'share')}>Share with employee</button>}{role === 'EMPLOYEE' && review.status === 'SHARED' && <button className="button button-secondary" disabled={busy} onClick={() => onReviewAction(review.id, 'acknowledge')}>Acknowledge review</button>}</li>)}</ul> : <p className="muted">No reviews are visible in your scope.</p>}</section>
  </>
}

function ProjectCard({ project, canManage, busy, onMilestoneCreate, onMilestoneStatus }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [status, setStatus] = useState('PLANNED')
  const [dueDate, setDueDate] = useState('')
  const projectStatuses = { PLANNED: 'Planned', ACTIVE: 'Active', ON_HOLD: 'On hold', COMPLETED: 'Completed', CANCELLED: 'Cancelled' }
  const milestones = project.milestones || []

  return <li className="project-card">
    <div className="project-card-top"><span className={`status-pill status-${project.status.toLowerCase()}`}>{projectStatuses[project.status] || project.status}</span><span className="muted">{project.team_name}</span></div>
    <h2>{project.name}</h2>
    {project.description && <p className="project-description">{project.description}</p>}
    <div className="project-progress"><div className="project-progress-heading"><span>Task progress</span><strong>{project.progress_percent || 0}%</strong></div><progress aria-label={`${project.name} progress`} max="100" value={project.progress_percent || 0} /><small>{project.task_count ? `${project.completed_task_count} of ${project.task_count - project.cancelled_task_count} non-cancelled tasks approved${project.cancelled_task_count ? ` · ${project.cancelled_task_count} cancelled` : ''}` : 'No tasks linked yet'}</small></div>
    <section className="milestone-section" aria-label={`${project.name} milestones`}>
      <div className="milestone-heading"><h3>Milestones</h3><span>{milestones.length}</span></div>
      {milestones.length ? <ol className="milestone-list">{milestones.map(milestone => <li key={milestone.id}>
        <div className="milestone-summary"><strong>{milestone.title}</strong>{milestone.due_date && <time dateTime={milestone.due_date}>Due {milestone.due_date}</time>}</div>
        {milestone.description && <p>{milestone.description}</p>}
        {canManage
          ? <label className="milestone-status-control">Status<select aria-label={`Milestone status for ${milestone.title}`} value={milestone.status} onChange={event => onMilestoneStatus(project.id, milestone.id, event.target.value)}>{Object.entries(milestoneStatuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
          : <span className={`status-pill status-${milestone.status.toLowerCase()}`}>{milestoneStatuses[milestone.status] || milestone.status}</span>}
      </li>)}</ol> : <p className="milestone-empty">No milestones added yet.</p>}
      {canManage && <details className="milestone-create"><summary>Add milestone</summary><form className="create-form" onSubmit={async event => {
        event.preventDefault()
        const created = await onMilestoneCreate(project.id, { title: title.trim(), description, status, due_date: dueDate || null })
        if (created) { setTitle(''); setDescription(''); setStatus('PLANNED'); setDueDate('') }
      }}>
        <label>Milestone title<input value={title} onChange={event => setTitle(event.target.value)} required /></label>
        <label>Milestone status<select value={status} onChange={event => setStatus(event.target.value)}>{Object.entries(milestoneStatuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Milestone due date<input type="date" value={dueDate} onChange={event => setDueDate(event.target.value)} /></label>
        <label className="wide-field">Description<textarea rows="2" value={description} onChange={event => setDescription(event.target.value)} /></label>
        <button className="button button-secondary" disabled={busy || !title.trim()}>Save milestone</button>
      </form></details>}
    </section>
    <div className="project-dates">{project.start_date && <span>Starts <strong>{project.start_date}</strong></span>}{project.due_date && <span>Due <strong>{project.due_date}</strong></span>}{!project.start_date && !project.due_date && <span>No dates set</span>}</div>
  </li>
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

function formatDuration(seconds) {
  const minutes = Math.floor((seconds || 0) / 60)
  const hours = Math.floor(minutes / 60)
  const remainder = minutes % 60
  if (hours && remainder) return `${hours} hr ${remainder} min`
  if (hours) return `${hours} hr`
  return `${minutes} minute${minutes === 1 ? '' : 's'}`
}

function toLocalDateTimeInput(value) {
  if (!value) return ''
  const date = new Date(value)
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000)
  return local.toISOString().slice(0, 16)
}

function toUtcDateTime(value) {
  return new Date(value).toISOString()
}

export function AttendanceView({ role, records, corrections = [], monthlySummary = null, onClockIn, onClockOut, onCorrectionCreate, onCorrectionAction, busy, error, success }) {
  const ownOpenRecord = records.find(record => record.is_mine && !record.ended_at)
  const manager = managementRoles.has(role)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [correctionRecordId, setCorrectionRecordId] = useState('')
  const [correctionStart, setCorrectionStart] = useState('')
  const [correctionEnd, setCorrectionEnd] = useState('')
  const [correctionReason, setCorrectionReason] = useState('')
  const [correctionComments, setCorrectionComments] = useState({})
  const completedMine = records.filter(record => record.is_mine && record.ended_at)
  const searchTerm = search.trim().toLocaleLowerCase()
  const filteredRecords = records.filter(record => {
    if (status === 'OPEN' && record.ended_at) return false
    if (status === 'COMPLETED' && !record.ended_at) return false
    return !searchTerm || [record.employee_name, record.employee_code].filter(Boolean).join(' ').toLocaleLowerCase().includes(searchTerm)
  })
  const openCount = filteredRecords.filter(record => !record.ended_at).length
  const monthlyRows = monthlySummary?.results || []
  const monthlyRecordCount = monthlyRows.reduce((sum, item) => sum + item.record_count, 0)
  const monthlySeconds = monthlyRows.reduce((sum, item) => sum + item.total_seconds, 0)
  const monthlyScheduledSeconds = monthlyRows.reduce((sum, item) => sum + (item.scheduled_seconds || 0), 0)
  const monthlyOvertimeSeconds = monthlyRows.reduce((sum, item) => sum + (item.overtime_seconds || 0), 0)
  const monthlyScheduledDays = monthlyRows.reduce((sum, item) => sum + (item.scheduled_days || 0), 0)
  const monthlyMissedDays = monthlyRows.reduce((sum, item) => sum + (item.missed_scheduled_days || 0), 0)
  const monthlyShortfallSeconds = monthlyRows.reduce((sum, item) => sum + (item.shortfall_seconds || 0), 0)
  return <>
    <header className="page-heading"><div><p className="eyebrow">MANUAL TIME RECORDS</p><h1>Attendance</h1><p className="muted">Clock times are recorded when you press the buttons; no device activity is collected.</p></div></header>
    <section className="attendance-clock-card" aria-label="Your attendance">
      <div><p className="eyebrow">YOUR STATUS</p><h2>{ownOpenRecord ? 'Clocked in' : 'Not clocked in'}</h2><p className="muted">{ownOpenRecord ? `Started ${new Date(ownOpenRecord.started_at).toLocaleString()} · ${formatDuration(ownOpenRecord.duration_seconds)} so far` : 'Start a manual attendance record when your work begins.'}</p></div>
      {ownOpenRecord
        ? <button className="button button-primary" disabled={busy} onClick={onClockOut}>Clock out</button>
        : <button className="button button-primary" disabled={busy} onClick={onClockIn}>Clock in</button>}
    </section>
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    <div className="attendance-summary-grid"><article><strong>{openCount} currently clocked in</strong><span>In the visible records</span></article><article><strong>{filteredRecords.length - openCount} completed</strong><span>Closed attendance intervals</span></article>{monthlySummary && <article><strong>{monthlyRecordCount} records this month</strong><span>{Math.floor(monthlySeconds / 3600)}h {Math.floor((monthlySeconds % 3600) / 60)}m recorded · {monthlySummary.month}</span></article>}{monthlySummary && monthlyScheduledDays > 0 && <><article><strong>{monthlyMissedDays} scheduled days without a record</strong><span>Across {monthlyScheduledDays} assigned days in {monthlySummary.month}.</span></article><article><strong>{formatDuration(monthlyShortfallSeconds)} below shift schedule</strong><span>{formatDuration(monthlyOvertimeSeconds)} above schedule. Informational only; not a payroll calculation.</span></article></>}</div>
    {monthlyRows.length > 0 && <section className="attendance-history attendance-reconciliation"><header><h2>Shift attendance reconciliation · {monthlySummary.month}</h2><p>Compares manual attendance records with configured shift assignments and organization holidays.</p></header><div className="table-wrap" role="region" aria-label="Shift attendance reconciliation table" tabIndex={0}><table><thead><tr><th scope="col">Employee</th><th scope="col">Scheduled</th><th scope="col">Recorded</th><th scope="col">No record</th><th scope="col">Shortfall</th><th scope="col">Above shift</th></tr></thead><tbody>{monthlyRows.map(item => <tr key={item.employee_id}><td>{item.employee_name} · {item.employee_code}</td><td>{item.scheduled_days} days · {formatDuration(item.scheduled_seconds)}</td><td>{item.attended_scheduled_days} days · {formatDuration(item.total_seconds)}</td><td>{item.missed_scheduled_days} days</td><td>{formatDuration(item.shortfall_seconds)}</td><td>{formatDuration(item.overtime_seconds)}</td></tr>)}</tbody></table></div><p className="muted">This is an informational comparison; it does not calculate payroll or determine legal overtime entitlements.</p></section>}
    <section className="attendance-history"><header><h2>{manager ? 'Team attendance' : 'Your attendance history'}</h2></header>
      <div className="attendance-filter-panel"><label>Search attendance<input aria-label="Search attendance" type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Employee name or ID" /></label><label>Attendance status<select value={status} onChange={event => setStatus(event.target.value)}><option value="">All records</option><option value="OPEN">Clocked in</option><option value="COMPLETED">Clocked out</option></select></label>{(search || status) && <button className="text-button" onClick={() => { setSearch(''); setStatus('') }}>Clear filters</button>}</div>
      <p className="attendance-result-count" role="status">Showing {filteredRecords.length} of {records.length} attendance records</p>
      {filteredRecords.length ? <ul>{filteredRecords.map(record => <li key={record.id}>
        <div><strong>{record.employee_name || (record.is_mine ? 'You' : 'Employee')} · {record.employee_code}</strong><span>Started {new Date(record.started_at).toLocaleString()}</span></div>
        <div><strong>{record.ended_at ? `Ended ${new Date(record.ended_at).toLocaleString()}` : 'In progress'}</strong><span>{formatDuration(record.duration_seconds)}</span></div>
      </li>)}</ul> : <p className="muted">{records.length ? 'No attendance records match these filters.' : 'No attendance records yet.'}</p>}
    </section>
    {completedMine.length > 0 && <form className="timesheet-form attendance-correction-form" onSubmit={event => { event.preventDefault(); onCorrectionCreate({ attendance_record_id: correctionRecordId, requested_started_at: toUtcDateTime(correctionStart), requested_ended_at: toUtcDateTime(correctionEnd), reason: correctionReason }); setCorrectionReason('') }}><h2>Request attendance correction</h2><p className="muted">A manager must approve changed clock times. Your recorded attendance stays as-is until approval.</p><div className="form-grid"><label>Attendance record<select aria-label="Attendance record to correct" value={correctionRecordId} onChange={event => { const record = completedMine.find(item => item.id === event.target.value); setCorrectionRecordId(event.target.value); setCorrectionStart(toLocalDateTimeInput(record?.started_at)); setCorrectionEnd(toLocalDateTimeInput(record?.ended_at)) }}><option value="">Choose a completed record</option>{completedMine.map(item => <option key={item.id} value={item.id}>{new Date(item.started_at).toLocaleString()} – {new Date(item.ended_at).toLocaleString()}</option>)}</select></label><label>Corrected start<input aria-label="Requested attendance start" type="datetime-local" value={correctionStart} onChange={event => setCorrectionStart(event.target.value)} required /></label><label>Corrected end<input aria-label="Requested attendance end" type="datetime-local" value={correctionEnd} onChange={event => setCorrectionEnd(event.target.value)} required /></label><label>Reason<input aria-label="Attendance correction reason" value={correctionReason} onChange={event => setCorrectionReason(event.target.value)} required /></label></div><button className="button button-secondary" disabled={busy || !correctionRecordId}>Send correction request</button></form>}
    <section className="attendance-history"><header><h2>{manager ? 'Attendance correction requests' : 'Your correction requests'}</h2></header>{corrections.length ? <ul>{corrections.map(item => <li key={item.id}><div><strong>{item.employee_name} · {item.employee_code}</strong><span>Requested {new Date(item.requested_started_at).toLocaleString()} – {new Date(item.requested_ended_at).toLocaleString()}</span><span>{item.reason}</span>{item.review_comment && <span>Manager note: {item.review_comment}</span>}</div><div><strong>{item.status}</strong>{manager && item.status === 'PENDING' && <><label>Review note<input aria-label={`Correction review note ${item.employee_code}`} value={correctionComments[item.id] || ''} onChange={event => setCorrectionComments(current => ({ ...current, [item.id]: event.target.value }))} /></label><button className="button button-secondary" disabled={busy} onClick={() => onCorrectionAction(item.id, 'approve')}>Approve correction</button><button className="button button-secondary" disabled={busy || !(correctionComments[item.id] || '').trim()} onClick={() => onCorrectionAction(item.id, 'reject', correctionComments[item.id])}>Reject correction</button></>}{!manager && item.status === 'PENDING' && <button className="button button-secondary" disabled={busy} onClick={() => onCorrectionAction(item.id, 'cancel')}>Cancel correction</button>}</div></li>)}</ul> : <p className="muted">No correction requests.</p>}</section>
  </>
}

export function TimesheetsView({ role, timesheets, projects, exportHref, onCreate, onUpdate, onTransition, busy, error, success }) {
  const [periodStart, setPeriodStart] = useState('')
  const [periodEnd, setPeriodEnd] = useState('')
  const [workDate, setWorkDate] = useState('')
  const [projectId, setProjectId] = useState(projects[0]?.id || '')
  const [description, setDescription] = useState('')
  const [duration, setDuration] = useState('60')
  const [billable, setBillable] = useState(false)
  const [comments, setComments] = useState({})
  const [editingId, setEditingId] = useState('')
  const manager = managementRoles.has(role)
  const handleCreate = event => {
    event.preventDefault()
    const values = { period_start: periodStart, period_end: periodEnd, entries: [{ work_date: workDate || periodStart, project_id: projectId || null, description, duration_minutes: Number(duration), billable }] }
    if (editingId) {
      onUpdate(editingId, values)
      setEditingId('')
    } else onCreate(values)
    setDescription('')
  }
  return <>
    <header className="page-heading"><div><p className="eyebrow">MANUAL WORK LOG</p><h1>Timesheets</h1><p className="muted">Record time against a project or task and send the period to your manager for review.</p></div><div className="timesheets-header-actions"><span className="count-chip">{timesheets.length} sheet{timesheets.length === 1 ? '' : 's'}</span><a className="button button-secondary" href={exportHref} download>Export CSV</a></div></header>
    <form className="form-card timesheet-form" onSubmit={handleCreate}>
      <h2>New timesheet</h2>
      <div className="form-grid"><label>Period starts<input aria-label="Timesheet period start" type="date" value={periodStart} onChange={event => setPeriodStart(event.target.value)} required /></label><label>Period ends<input aria-label="Timesheet period end" type="date" value={periodEnd} onChange={event => setPeriodEnd(event.target.value)} required /></label>
      <label>Work date<input aria-label="Timesheet work date" type="date" value={workDate || periodStart} onChange={event => setWorkDate(event.target.value)} required /></label><label>Project<select aria-label="Timesheet project" value={projectId} onChange={event => setProjectId(event.target.value)}><option value="">Choose project</option>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><label>Duration in minutes<input aria-label="Duration in minutes" type="number" min="1" max="1440" value={duration} onChange={event => setDuration(event.target.value)} required /></label>
      <label className="form-span">Work description<input aria-label="Timesheet description" value={description} onChange={event => setDescription(event.target.value)} maxLength="500" required /></label><label className="checkbox-label"><input type="checkbox" checked={billable} onChange={event => setBillable(event.target.checked)} />Billable time</label></div>
      {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
      <button className="button button-primary" disabled={busy || !projectId}>{busy ? 'Saving…' : editingId ? 'Save correction' : 'Create draft timesheet'}</button>
    </form>
    <section className="attendance-history"><header><h2>{manager ? 'Team timesheets' : 'Your timesheets'}</h2></header>
      {timesheets.length ? <ul>{timesheets.map(sheet => <li key={sheet.id}><div><strong>{sheet.employee_name || 'Your timesheet'} · {sheet.employee_code || ''}</strong><span>{sheet.period_start} – {sheet.period_end} · {Math.floor((sheet.total_minutes || 0) / 60)}h {(sheet.total_minutes || 0) % 60}m</span><span>{(sheet.entries || []).map(entry => `${entry.work_date}: ${entry.description} (${entry.duration_minutes} min${entry.billable ? ', billable' : ''})`).join(' · ')}</span>{sheet.review_comment && <span>Manager note: {sheet.review_comment}</span>}</div><div><strong>{sheet.status}</strong>{sheet.status === 'DRAFT' && <button className="button button-secondary" disabled={busy} onClick={() => onTransition(sheet.id, 'submit')}>Submit timesheet</button>}{!manager && sheet.status === 'REJECTED' && <button className="button button-secondary" onClick={() => { const entry = sheet.entries?.[0]; setEditingId(sheet.id); setPeriodStart(sheet.period_start); setPeriodEnd(sheet.period_end); setWorkDate(entry?.work_date || sheet.period_start); setProjectId(entry?.project_id || projects[0]?.id || ''); setDescription(entry?.description || ''); setDuration(String(entry?.duration_minutes || 60)); setBillable(Boolean(entry?.billable)) }}>Edit correction</button>}{manager && sheet.status === 'SUBMITTED' && <><label>Review note<input aria-label={`Review note for ${sheet.employee_code || 'timesheet'}`} value={comments[sheet.id] || ''} onChange={event => setComments(current => ({ ...current, [sheet.id]: event.target.value }))} /></label><button className="button button-secondary" disabled={busy} onClick={() => onTransition(sheet.id, 'approve')}>Approve timesheet</button><button className="button button-secondary" disabled={busy || !(comments[sheet.id] || '').trim()} onClick={() => onTransition(sheet.id, 'reject', comments[sheet.id])}>Reject timesheet</button></>}</div></li>)}</ul> : <p className="muted">No timesheets yet. Create a draft and submit it when ready.</p>}
    </section>
  </>
}

export function LeaveView({ role, leaveTypes, leaveRequests, leaveBalances, onCreateType, onUpdateType, onCreateRequest, onAction, busy, error, success }) {
  const canConfigure = ['COMPANY_ADMIN', 'HR_ADMIN'].includes(role)
  const manager = managementRoles.has(role)
  const [name, setName] = useState('')
  const [paid, setPaid] = useState(true)
  const [allowance, setAllowance] = useState('')
  const [requiresReason, setRequiresReason] = useState(true)
  const [halfDayAllowed, setHalfDayAllowed] = useState(true)
  const [editingTypeId, setEditingTypeId] = useState('')
  const [leaveTypeId, setLeaveTypeId] = useState(leaveTypes[0]?.id || '')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [halfDay, setHalfDay] = useState(false)
  const [reason, setReason] = useState('')
  const [comments, setComments] = useState({})
  const createType = event => {
    event.preventDefault()
    const values = { name, paid, annual_allowance_days: allowance === '' ? null : allowance, requires_reason: requiresReason, half_day_allowed: halfDayAllowed }
    if (editingTypeId) onUpdateType(editingTypeId, values)
    else onCreateType(values)
    setEditingTypeId('')
    setName('')
  }
  const createRequest = event => {
    event.preventDefault()
    onCreateRequest({ leave_type_id: leaveTypeId, start_date: startDate, end_date: endDate, half_day: halfDay, reason })
    setReason('')
  }
  return <>
    <header className="page-heading"><div><p className="eyebrow">TIME AWAY</p><h1>Leave</h1><p className="muted">Your organization controls leave options and allowances. Requests use calendar days unless a policy is changed.</p></div><span className="count-chip">{leaveRequests.length} request{leaveRequests.length === 1 ? '' : 's'}</span></header>
    {canConfigure && <form className="timesheet-form leave-policy-form" onSubmit={createType}><h2>Configure a leave type</h2><div className="form-grid"><label>Leave type name<input aria-label="Leave type name" value={name} onChange={event => setName(event.target.value)} required /></label><label>Annual allowance (days, blank means not configured)<input aria-label="Annual leave allowance" type="number" min="0" step="0.5" value={allowance} onChange={event => setAllowance(event.target.value)} /></label><label className="checkbox-label"><input type="checkbox" checked={paid} onChange={event => setPaid(event.target.checked)} />Paid leave</label><label className="checkbox-label"><input type="checkbox" checked={requiresReason} onChange={event => setRequiresReason(event.target.checked)} />Require a reason</label><label className="checkbox-label"><input type="checkbox" checked={halfDayAllowed} onChange={event => setHalfDayAllowed(event.target.checked)} />Allow half-day requests</label></div><button className="button button-secondary" disabled={busy}>{editingTypeId ? 'Update leave type' : 'Save leave type'}</button><div className="leave-type-list">{leaveTypes.map(item => <button type="button" className="text-button" key={item.id} onClick={() => { setEditingTypeId(item.id); setName(item.name); setPaid(item.paid); setAllowance(item.annual_allowance_days ?? ''); setRequiresReason(item.requires_reason); setHalfDayAllowed(item.half_day_allowed) }}>Edit {item.name}</button>)}</div></form>}
    <form className="timesheet-form leave-request-form" onSubmit={createRequest}><h2>Request leave</h2><div className="form-grid"><label>Leave type<select aria-label="Leave type" value={leaveTypeId} onChange={event => setLeaveTypeId(event.target.value)} required><option value="">Choose leave type</option>{leaveTypes.map(item => <option key={item.id} value={item.id}>{item.name} · {item.paid ? 'paid' : 'unpaid'}</option>)}</select></label><label>First day<input aria-label="Leave start date" type="date" value={startDate} onChange={event => setStartDate(event.target.value)} required /></label><label>Last day<input aria-label="Leave end date" type="date" value={endDate} onChange={event => setEndDate(event.target.value)} required /></label><label className="form-span">Reason<input aria-label="Leave reason" value={reason} onChange={event => setReason(event.target.value)} /></label><label className="checkbox-label"><input type="checkbox" checked={halfDay} onChange={event => setHalfDay(event.target.checked)} />Half day</label></div>{error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}<button className="button button-primary" disabled={busy || !leaveTypeId}>Submit leave request</button></form>
    <section className="attendance-summary-grid">{leaveBalances.map(balance => <article key={`${balance.employee_id || 'self'}:${balance.leave_type_id}`}><strong>{balance.employee_name ? `${balance.employee_name} · ${balance.leave_type_name}` : balance.leave_type_name}</strong><span>{balance.used_days} days used · {balance.remaining_days === null ? 'No allowance configured' : `${balance.remaining_days} days remaining`}</span></article>)}</section>
    <section className="attendance-history"><header><h2>{manager ? 'Team leave requests' : 'Your leave requests'}</h2></header>{leaveRequests.length ? <ul>{leaveRequests.map(item => <li key={item.id}><div><strong>{item.employee_name || 'Your request'} · {item.employee_code || ''}</strong><span>{item.leave_type_name} · {item.start_date} to {item.end_date} · {item.requested_days} day{item.requested_days === 1 ? '' : 's'} · {item.paid ? 'paid' : 'unpaid'}</span><span>{item.reason}</span>{item.review_comment && <span>Manager note: {item.review_comment}</span>}</div><div><strong>{item.status}</strong>{manager && item.status === 'PENDING' && <><label>Review note<input aria-label={`Leave review note for ${item.employee_code || 'request'}`} value={comments[item.id] || ''} onChange={event => setComments(current => ({ ...current, [item.id]: event.target.value }))} /></label><button className="button button-secondary" disabled={busy} onClick={() => onAction(item.id, 'approve')}>Approve leave</button><button className="button button-secondary" disabled={busy || !(comments[item.id] || '').trim()} onClick={() => onAction(item.id, 'reject', comments[item.id])}>Reject leave</button></>}{!manager && ['PENDING', 'REJECTED'].includes(item.status) && <button className="button button-secondary" disabled={busy} onClick={() => onAction(item.id, 'cancel')}>Cancel leave</button>}</div></li>)}</ul> : <p className="muted">No leave requests yet.</p>}</section>
  </>
}

export function ShiftsView({ role, employees, patterns, assignments, onCreatePattern, onAssign, busy, error, success }) {
  const canConfigure = ['COMPANY_ADMIN', 'HR_ADMIN'].includes(role)
  const canAssign = managementRoles.has(role)
  const [name, setName] = useState('')
  const [startTime, setStartTime] = useState('09:00')
  const [endTime, setEndTime] = useState('17:00')
  const [breakMinutes, setBreakMinutes] = useState('30')
  const [crossesMidnight, setCrossesMidnight] = useState(false)
  const [workdays, setWorkdays] = useState([0, 1, 2, 3, 4])
  const [employeeId, setEmployeeId] = useState(employees[0]?.id || '')
  const [patternId, setPatternId] = useState(patterns[0]?.id || '')
  const [effectiveFrom, setEffectiveFrom] = useState('')
  const [effectiveTo, setEffectiveTo] = useState('')
  const createPattern = event => {
    event.preventDefault()
    onCreatePattern({ name, start_time: startTime, end_time: endTime, crosses_midnight: crossesMidnight, break_minutes: Number(breakMinutes), workdays })
    setName('')
  }
  const assign = event => {
    event.preventDefault()
    onAssign({ employee_id: employeeId, shift_pattern_id: patternId, effective_from: effectiveFrom, effective_to: effectiveTo || null })
  }
  return <>
    <header className="page-heading"><div><p className="eyebrow">SCHEDULED WORK</p><h1>Shifts</h1><p className="muted">Workdays, shift hours and break minutes come from patterns configured by your organization.</p></div><span className="count-chip">{assignments.length} assignment{assignments.length === 1 ? '' : 's'}</span></header>
    {canConfigure && <form className="timesheet-form shift-pattern-form" onSubmit={createPattern}><h2>Configure a shift pattern</h2><div className="form-grid"><label>Pattern name<input aria-label="Shift pattern name" value={name} onChange={event => setName(event.target.value)} required /></label><label>Break (minutes)<input aria-label="Shift break minutes" type="number" min="0" max="480" value={breakMinutes} onChange={event => setBreakMinutes(event.target.value)} required /></label><label>Start time<input aria-label="Shift start time" type="time" value={startTime} onChange={event => setStartTime(event.target.value)} required /></label><label>End time<input aria-label="Shift end time" type="time" value={endTime} onChange={event => setEndTime(event.target.value)} required /></label><label className="checkbox-label"><input type="checkbox" checked={crossesMidnight} onChange={event => setCrossesMidnight(event.target.checked)} />Ends the next day</label><div className="shift-weekdays" role="group" aria-label="Shift workdays">{['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((label, day) => <label className="checkbox-label" key={label}><input type="checkbox" checked={workdays.includes(day)} onChange={event => setWorkdays(current => event.target.checked ? [...current, day].sort() : current.filter(item => item !== day))} />{label}</label>)}</div></div><button className="button button-secondary" disabled={busy || !workdays.length}>Save shift pattern</button></form>}
    {canAssign && <form className="timesheet-form shift-assignment-form" onSubmit={assign}><h2>Assign a shift</h2><div className="form-grid"><label>Employee<select aria-label="Shift employee" value={employeeId} onChange={event => setEmployeeId(event.target.value)} required><option value="">Choose employee</option>{employees.map(item => <option key={item.id} value={item.id}>{item.employee_code} · {item.email || item.name}</option>)}</select></label><label>Shift pattern<select aria-label="Shift pattern" value={patternId} onChange={event => setPatternId(event.target.value)} required><option value="">Choose pattern</option>{patterns.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Effective from<input aria-label="Shift effective from" type="date" value={effectiveFrom} onChange={event => setEffectiveFrom(event.target.value)} required /></label><label>Effective to (optional)<input aria-label="Shift effective to" type="date" value={effectiveTo} onChange={event => setEffectiveTo(event.target.value)} /></label></div>{error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}<button className="button button-primary" disabled={busy || !patternId || !employeeId}>Assign shift</button></form>}
    {!canAssign && error && <p role="alert" className="inline-error">{error}</p>}{!canAssign && success && <p role="status" className="inline-success">{success}</p>}
    <section className="attendance-history"><header><h2>Shift assignments</h2></header>{assignments.length ? <ul>{assignments.map(item => <li key={item.id}><div><strong>{item.employee_name || 'Your shift'} · {item.employee_code || ''}</strong><span>{item.shift_name} · {item.start_time?.slice(0, 5)}–{item.end_time?.slice(0, 5)}{item.crosses_midnight ? ' (next day)' : ''} · {item.break_minutes} min break</span><span>Workdays: {(item.workdays || []).map(day => ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][day]).join(', ')} · {item.effective_from}{item.effective_to ? ` to ${item.effective_to}` : ' onward'}</span></div></li>)}</ul> : <p className="muted">No shift assignments yet.</p>}</section>
  </>
}

const helpdeskStatuses = { OPEN: 'Open', IN_PROGRESS: 'In progress', RESOLVED: 'Resolved' }

export function HelpdeskView({ role, tickets, slaPolicy, onSlaUpdate, onCreate, onStatusUpdate, onReply, onAttachmentUpload, onAttachmentDownload, busy, error, success }) {
  const [subject, setSubject] = useState('')
  const [description, setDescription] = useState('')
  const [replies, setReplies] = useState({})
  const [responseHours, setResponseHours] = useState(slaPolicy?.first_response_hours ?? '')
  const [resolutionHours, setResolutionHours] = useState(slaPolicy?.resolution_hours ?? '')
  const [attachmentRetentionDays, setAttachmentRetentionDays] = useState(slaPolicy?.attachment_retention_days ?? '')
  const canManage = managementRoles.has(role)
  const canConfigureSla = ['COMPANY_ADMIN', 'HR_ADMIN'].includes(role)
  useEffect(() => {
    setResponseHours(slaPolicy?.first_response_hours ?? '')
    setResolutionHours(slaPolicy?.resolution_hours ?? '')
    setAttachmentRetentionDays(slaPolicy?.attachment_retention_days ?? '')
  }, [slaPolicy?.first_response_hours, slaPolicy?.resolution_hours, slaPolicy?.attachment_retention_days])
  const formatTime = value => value ? new Date(value).toLocaleString() : ''
  const slaState = (deadline, completedAt) => {
    if (!deadline) return null
    if (completedAt) return new Date(completedAt) <= new Date(deadline) ? 'met' : 'missed'
    return new Date(deadline) < new Date() ? 'overdue' : 'on track'
  }
  return <>
    <header className="page-heading"><div><p className="eyebrow">PRIVATE SUPPORT</p><h1>Helpdesk</h1><p className="muted">Tickets and text replies are visible to their requester and authorized support team.</p></div><span className="count-chip">{tickets.length} ticket{tickets.length === 1 ? '' : 's'}</span></header>
    {canConfigureSla && <form className="timesheet-form helpdesk-sla-form" onSubmit={event => { event.preventDefault(); onSlaUpdate({ first_response_hours: Number(responseHours), resolution_hours: Number(resolutionHours), attachment_retention_days: attachmentRetentionDays ? Number(attachmentRetentionDays) : null }) }}><h2>Helpdesk response targets</h2><p className="muted">Targets use elapsed hours and apply to tickets created after saving. Blank attachment retention disables automatic pruning.</p><div className="form-grid"><label>First response (hours)<input aria-label="First response target in hours" type="number" min="1" max="720" value={responseHours} onChange={event => setResponseHours(event.target.value)} required /></label><label>Resolution (hours)<input aria-label="Resolution target in hours" type="number" min="1" max="2160" value={resolutionHours} onChange={event => setResolutionHours(event.target.value)} required /></label><label>Attachment retention (days, optional)<input aria-label="Helpdesk attachment retention days" type="number" min="1" max="3650" value={attachmentRetentionDays} onChange={event => setAttachmentRetentionDays(event.target.value)} /></label></div><button className="button button-secondary" disabled={busy}>Save helpdesk targets</button></form>}
    <details className="create-panel" open={tickets.length === 0}><summary><span className="create-plus">+</span><span><strong>Open a support ticket</strong><small>Describe the issue; replies stay in this organization and ticket scope.</small></span></summary>
      <form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onCreate({ subject: subject.trim(), description: description.trim() }); if (saved) { setSubject(''); setDescription('') } }}>
        <label>Ticket subject<input aria-label="Ticket subject" value={subject} onChange={event => setSubject(event.target.value)} required maxLength={180} /></label>
        <label className="wide-field">Ticket description<textarea aria-label="Ticket description" rows="3" value={description} onChange={event => setDescription(event.target.value)} required /></label>
        <button className="button button-primary" disabled={busy}>Submit ticket</button>
      </form>
    </details>
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    <ul className="helpdesk-list">{tickets.map(ticket => <li className="task-card helpdesk-ticket" key={ticket.id}>
      <div className="task-card-top"><span className="priority-label">{ticket.requester_name || (ticket.is_mine ? 'Your request' : ticket.requester_code)}</span><span className={`status-pill status-${ticket.status.toLowerCase()}`}>{helpdeskStatuses[ticket.status] || ticket.status}</span></div>
      <h2>{ticket.subject}</h2><p className="task-description">{ticket.description}</p>
      {(ticket.first_response_due_at || ticket.resolution_due_at) && <div className="ticket-sla" aria-label={`SLA details for ${ticket.subject}`}>
        <p><strong>First response:</strong> {ticket.first_responded_at ? `responded ${formatTime(ticket.first_responded_at)} · ${slaState(ticket.first_response_due_at, ticket.first_responded_at)}` : `due ${formatTime(ticket.first_response_due_at)} · ${slaState(ticket.first_response_due_at, null)}`}</p>
        <p><strong>Resolution:</strong> {ticket.resolved_at ? `resolved ${formatTime(ticket.resolved_at)} · ${slaState(ticket.resolution_due_at, ticket.resolved_at)}` : `due ${formatTime(ticket.resolution_due_at)} · ${slaState(ticket.resolution_due_at, null)}`}</p>
      </div>}
      {!ticket.first_response_due_at && canManage && <p className="muted">No SLA target was configured when this ticket was opened.</p>}
      {canManage && <label className="ticket-status-field">Ticket status for {ticket.subject}<select aria-label={`Ticket status for ${ticket.subject}`} value={ticket.status} onChange={event => onStatusUpdate(ticket.id, event.target.value)}>{Object.entries(helpdeskStatuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>}
      {!!ticket.messages?.length && <ol className="ticket-messages">{ticket.messages.map(message => <li key={message.id}><strong>{message.author_name || 'Support'}</strong><p>{message.body}</p><time dateTime={message.created_at}>{new Date(message.created_at).toLocaleString()}</time></li>)}</ol>}
      {!!ticket.attachments?.length && <ul className="ticket-attachments" aria-label={`Attachments for ${ticket.subject}`}>{ticket.attachments.map(attachment => <li key={attachment.id}><span>{attachment.original_filename} · {Math.ceil(attachment.file_size / 1024)} KB</span><button className="text-button" onClick={() => onAttachmentDownload(ticket.id, attachment)}>Download attachment</button></li>)}</ul>}
      <label className="ticket-attachment-upload">Attach PDF or image<input aria-label={`Attachment for ${ticket.subject}`} type="file" accept=".pdf,.png,.jpg,.jpeg" disabled={busy} onChange={async event => { const file = event.target.files?.[0]; if (file && await onAttachmentUpload(ticket.id, file)) event.target.value = '' }} /></label>
      <form className="ticket-reply-form" onSubmit={event => { event.preventDefault(); const body = (replies[ticket.id] || '').trim(); if (!body) return; onReply(ticket.id, body); setReplies(current => ({ ...current, [ticket.id]: '' })) }}>
        <label>Reply<textarea aria-label={`Reply to ${ticket.subject}`} rows="2" value={replies[ticket.id] || ''} onChange={event => setReplies(current => ({ ...current, [ticket.id]: event.target.value }))} required /></label>
        <button className="button button-secondary" disabled={busy || !replies[ticket.id]?.trim()}>Send reply</button>
      </form>
    </li>)}</ul>
    {!tickets.length && <EmptyState title="No support tickets" detail="New requests and support replies will appear here." />}
  </>
}

export function CalendarView({ events, teams, role, feedUrl, googleConnected, onGoogleConnect, onGoogleSync, onGoogleDisconnect, onFeedCreate, onFeedRevoke, onCreate, busy, error, success }) {
  const [teamId, setTeamId] = useState('')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [startsAt, setStartsAt] = useState('')
  const [endsAt, setEndsAt] = useState('')
  const [repeatsWeekly, setRepeatsWeekly] = useState(false)
  const [recurrenceUntil, setRecurrenceUntil] = useState('')
  const canManage = managementRoles.has(role)
  return <>
    <header className="page-heading"><div><p className="eyebrow">TEAM SCHEDULE</p><h1>Calendar</h1><p className="muted">Shared team events with a live read-only subscription for Apple Calendar, Google Calendar and Outlook.</p></div><span className="count-chip">{events.length} event{events.length === 1 ? '' : 's'}</span></header>
    <section className="report-panel calendar-feed-panel"><div><h2>Sync with another calendar</h2><p className="muted">The private ICS link updates when you add or change team events. Anyone with the link can view events in your organization scope.</p></div>{feedUrl ? <><label>Private subscription URL<input aria-label="Private calendar subscription URL" readOnly value={feedUrl} /></label><div className="document-actions"><button className="button button-secondary" onClick={async () => { try { await navigator.clipboard.writeText(feedUrl) } catch { return } }}>Copy subscription URL</button><button className="text-button" disabled={busy} onClick={onFeedRevoke}>Revoke link</button></div></> : <button className="button button-secondary" disabled={busy} onClick={onFeedCreate}>Create private subscription link</button>}</section>
    <section className="report-panel calendar-feed-panel"><div><h2>Google Calendar account sync</h2><p className="muted">Connect your Google account, then sync the WorkSphere events visible to you into its primary calendar. This is a one-way sync from WorkSphere; Google events are not imported.</p></div>{googleConnected ? <div className="document-actions"><button className="button button-primary" disabled={busy} onClick={onGoogleSync}>Sync now</button><button className="button button-secondary" disabled={busy} onClick={onGoogleDisconnect}>Disconnect Google</button></div> : <button className="button button-secondary" disabled={busy} onClick={onGoogleConnect}>Connect Google Calendar</button>}</section>
    {canManage && <details className="create-panel" open={!events.length}><summary><span className="create-plus">+</span><span><strong>Schedule a team event</strong><small>Choose the team and set the start/end time.</small></span></summary>
      <form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onCreate({ team_id: teamId, title: title.trim(), description, starts_at: new Date(startsAt).toISOString(), ends_at: new Date(endsAt).toISOString(), repeats_weekly: repeatsWeekly, recurrence_until: repeatsWeekly ? recurrenceUntil : null }); if (saved) { setTitle(''); setDescription(''); setStartsAt(''); setEndsAt(''); setRepeatsWeekly(false); setRecurrenceUntil('') } }}>
        <label>Event title<input aria-label="Event title" value={title} onChange={event => setTitle(event.target.value)} required /></label>
        <label>Event team<select aria-label="Event team" value={teamId} onChange={event => setTeamId(event.target.value)} required><option value="">Choose a team</option>{teams.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}</select></label>
        <label>Event starts<input aria-label="Event starts" type="datetime-local" value={startsAt} onChange={event => setStartsAt(event.target.value)} required /></label>
        <label>Event ends<input aria-label="Event ends" type="datetime-local" value={endsAt} onChange={event => setEndsAt(event.target.value)} required /></label>
        <label className="wide-field">Description<textarea rows="2" value={description} onChange={event => setDescription(event.target.value)} /></label>
        <label className="wide-field"><span><input type="checkbox" checked={repeatsWeekly} onChange={event => setRepeatsWeekly(event.target.checked)} /> Repeat weekly</span></label>
        {repeatsWeekly && <label>Repeat through<input aria-label="Repeat through" type="date" value={recurrenceUntil} onChange={event => setRecurrenceUntil(event.target.value)} required /></label>}
        <button className="button button-primary" disabled={busy || !teamId}>Create event</button>
      </form>
    </details>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    {events.length ? <ul className="calendar-event-list">{events.map(item => <li className="task-card" key={item.occurrence_key || item.id}><div className="task-card-top"><span className="priority-label">{item.team_name}</span><span>{new Date(item.starts_at).toLocaleString()}</span></div><h2>{item.title}</h2>{item.description && <p className="task-description">{item.description}</p>}<p className="calendar-event-end">Ends {new Date(item.ends_at).toLocaleString()}</p>{item.repeats_weekly && <p className="muted">Repeats weekly through {item.recurrence_until}</p>}</li>)}</ul> : <EmptyState title="No team events" detail={canManage ? 'Schedule a team event to share a clear date and time.' : 'Events shared with your teams will appear here.'} />}
  </>
}

export function AnnouncementsView({ role, announcements, onCreate, busy, error, success }) {
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const canManage = managementRoles.has(role)
  return <>
    <header className="page-heading"><div><p className="eyebrow">ORGANIZATION UPDATES</p><h1>Announcements</h1><p className="muted">Messages published by management are visible to every active organization member.</p></div><span className="count-chip">{announcements.length} update{announcements.length === 1 ? '' : 's'}</span></header>
    {canManage && <details className="create-panel" open={!announcements.length}><summary><span className="create-plus">+</span><span><strong>Publish an announcement</strong><small>Everyone in this organization can read it.</small></span></summary>
      <form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onCreate({ title: title.trim(), body: body.trim() }); if (saved) { setTitle(''); setBody('') } }}>
        <label>Announcement title<input aria-label="Title" value={title} onChange={event => setTitle(event.target.value)} maxLength={160} required /></label>
        <label className="wide-field">Announcement message<textarea aria-label="Announcement message" rows="4" value={body} onChange={event => setBody(event.target.value)} maxLength={5000} required /></label>
        <button className="button button-primary" disabled={busy}>Publish announcement</button>
      </form>
    </details>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    {announcements.length ? <ul className="announcement-list">{announcements.map(item => <li className="task-card" key={item.id}><div className="task-card-top"><span className="priority-label">{item.created_by_name || 'Management'}</span><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time></div><h2>{item.title}</h2><p className="announcement-body">{item.body}</p></li>)}</ul> : <EmptyState title="No announcements yet" detail={canManage ? 'Publish an update for everyone in your organization.' : 'Organization updates will appear here.'} />}
  </>
}

const assetStatusNames = { AVAILABLE: 'Available', ASSIGNED: 'Assigned', MAINTENANCE: 'Maintenance', RETIRED: 'Retired' }

export function AssetsView({ role, assets, employees, teams, onCreate, busy, error, success }) {
  const [assetCode, setAssetCode] = useState('')
  const [name, setName] = useState('')
  const [category, setCategory] = useState('')
  const [serialNumber, setSerialNumber] = useState('')
  const [teamId, setTeamId] = useState('')
  const [employeeId, setEmployeeId] = useState('')
  const canManage = managementRoles.has(role)
  return <>
    <header className="page-heading"><div><p className="eyebrow">TEAM INVENTORY</p><h1>Assets</h1><p className="muted">Management sees its authorized inventory; employees see equipment assigned to them.</p></div><span className="count-chip">{assets.length} asset{assets.length === 1 ? '' : 's'}</span></header>
    {canManage && <details className="create-panel" open={!assets.length}><summary><span className="create-plus">+</span><span><strong>Register team equipment</strong><small>Use an organization-unique asset code; assignment is optional.</small></span></summary>
      <form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onCreate({ asset_code: assetCode.trim(), name: name.trim(), category: category.trim(), serial_number: serialNumber.trim(), team_id: teamId, ...(employeeId ? { employee_id: employeeId } : {}) }); if (saved) { setAssetCode(''); setName(''); setCategory(''); setSerialNumber(''); setEmployeeId('') } }}>
        <label>Asset code<input aria-label="Asset code" value={assetCode} onChange={event => setAssetCode(event.target.value)} maxLength={48} required /></label>
        <label>Asset name<input aria-label="Asset name" value={name} onChange={event => setName(event.target.value)} maxLength={160} required /></label>
        <label>Category<input value={category} onChange={event => setCategory(event.target.value)} maxLength={100} required /></label>
        <label>Team<select aria-label="Team" value={teamId} onChange={event => { setTeamId(event.target.value); setEmployeeId('') }} required><option value="">Choose a team</option>{teams.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}</select></label>
        <label>Assign to employee<select value={employeeId} onChange={event => setEmployeeId(event.target.value)} disabled={!teamId}><option value="">Leave unassigned</option>{employees.map(employee => <option key={employee.id} value={employee.id}>{[employee.first_name, employee.last_name].filter(Boolean).join(' ') || employee.email || employee.employee_code}</option>)}</select></label>
        <label>Serial number (optional)<input value={serialNumber} onChange={event => setSerialNumber(event.target.value)} maxLength={160} /></label>
        <button className="button button-primary" disabled={busy || !teamId}>Register asset</button>
      </form>
    </details>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    {assets.length ? <ul className="asset-list">{assets.map(asset => <li className="task-card" key={asset.id}><div className="task-card-top"><span className="priority-label">{asset.asset_code} · {asset.team_name}</span><span className={`status-pill status-${asset.status.toLowerCase()}`}>{assetStatusNames[asset.status] || asset.status}</span></div><h2>{asset.name}</h2><p className="task-description">{asset.category}{asset.employee_name ? ` · Assigned to ${asset.employee_name}` : ' · Unassigned'}</p></li>)}</ul> : <EmptyState title="No assets in this view" detail={canManage ? 'Register equipment to start tracking team inventory.' : 'Equipment assigned to you will appear here.'} />}
  </>
}

const documentCategories = { PERSONAL: 'Personal', CONTRACT: 'Contract', CERTIFICATION: 'Certification', OTHER: 'Other' }

export function DocumentsView({ role, employees, documents, retentionPolicy, onRetentionUpdate, onRetentionDisable, onUpload, onDownload, onDelete, busy, error, success }) {
  const [title, setTitle] = useState('')
  const [category, setCategory] = useState('OTHER')
  const [employeeId, setEmployeeId] = useState('')
  const [file, setFile] = useState(null)
  const [retentionDays, setRetentionDays] = useState(retentionPolicy?.retention_days || '')
  const canManage = adminRoles.has(role) || role === 'MANAGER'
  const canConfigureRetention = adminRoles.has(role)
  const submit = async event => {
    event.preventDefault()
    const form = event.currentTarget
    if (!file) return
    const body = new FormData()
    body.append('title', title.trim())
    body.append('category', category)
    body.append('file', file)
    if (canManage) body.append('employee_id', employeeId)
    const saved = await onUpload(body)
    if (saved) { setTitle(''); setCategory('OTHER'); setEmployeeId(''); setFile(null); form.reset() }
  }
  return <>
    <header className="page-heading"><div><p className="eyebrow">EMPLOYEE RECORDS</p><h1>Documents</h1><p className="muted">Managers can view and manage employee PDFs across their organization. Employees can access their own files.</p></div><span className="count-chip">{documents.length} document{documents.length === 1 ? '' : 's'}</span></header>
    <details className="create-panel" open={!documents.length}><summary><span className="create-plus">+</span><span><strong>{canManage ? 'Add an employee document' : 'Upload a private document'}</strong><small>PDF only, maximum 10 MB. Files are downloaded through authenticated API access.</small></span></summary>
      <form className="create-form" onSubmit={submit}>
        <label>Document title<input aria-label="Document title" value={title} onChange={event => setTitle(event.target.value)} maxLength={160} required /></label>
        {canManage && <label>Employee<select aria-label="Employee" value={employeeId} onChange={event => setEmployeeId(event.target.value)} required><option value="">Choose an employee</option>{employees.map(employee => <option key={employee.id} value={employee.id}>{[employee.first_name, employee.last_name].filter(Boolean).join(' ') || employee.email || employee.employee_code}</option>)}</select></label>}
        <label>Document type<select value={category} onChange={event => setCategory(event.target.value)}>{Object.entries(documentCategories).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>PDF file<input aria-label="PDF file" type="file" accept="application/pdf,.pdf" onChange={event => setFile(event.target.files?.[0] || null)} /></label>
        {file && file.size > 10 * 1024 * 1024 && <p role="alert" className="form-error">PDF files must be 10 MB or smaller.</p>}
        <button className="button button-primary" disabled={busy || !file || file.size > 10 * 1024 * 1024 || (canManage && !employeeId)}>{busy ? 'Uploading…' : 'Upload document'}</button>
      </form>
    </details>
    {canConfigureRetention && <section className="content-section"><h2>Document retention</h2><p className="muted">When enabled, PDFs are automatically deleted after the configured number of days from upload. No automatic deletion occurs until you set a policy.</p><form className="timesheet-form" onSubmit={event => { event.preventDefault(); if (retentionDays) onRetentionUpdate(retentionDays) }}><label>Keep documents for (days)<input aria-label="Document retention days" type="number" min="1" max="36500" value={retentionDays} onChange={event => setRetentionDays(event.target.value)} required /></label><div className="document-actions"><button className="button button-secondary" disabled={busy || !retentionDays}>Save retention policy</button>{retentionPolicy?.retention_days && <button type="button" className="text-button" disabled={busy} onClick={onRetentionDisable}>Disable automatic deletion</button>}</div><p className="muted">Current policy: {retentionPolicy?.retention_days ? `${retentionPolicy.retention_days} days` : 'disabled'}.</p></form></section>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    {documents.length ? <ul className="employee-document-list">{documents.map(item => <li className="task-card" key={item.id}><div className="task-card-top"><span className="priority-label">{item.employee_name} · {item.employee_code}</span><span className="status-pill">{documentCategories[item.category] || item.category}</span></div><h2>{item.title}</h2><p className="task-description">PDF · {Math.max(1, Math.ceil((item.file_size || 0) / 1024))} KB · Added {new Date(item.created_at).toLocaleDateString()}</p><div className="document-actions"><button className="button button-secondary" onClick={() => onDownload(item)}>Download PDF</button><button className="text-button" onClick={() => { if (window.confirm(`Delete “${item.title}”?`)) onDelete(item.id) }}>Delete</button></div></li>)}</ul> : <EmptyState title="No private documents" detail={canManage ? 'Add a PDF to an employee record.' : 'Your uploaded documents will appear here.'} />}
  </>
}

function TaskSummary({ task }) {
  return <li className="task-summary"><span className="task-check" aria-hidden="true">{task.status === 'APPROVED' ? '✓' : '·'}</span><span className="task-summary-title"><strong>{task.title}</strong><small>{task.assigned_to_name || 'Assigned to you'}</small></span><span className={`status-pill status-${task.status.toLowerCase()}`}>{taskStatuses[task.status] || task.status}</span></li>
}

export function TaskListView({ tasks, employees, projects = [], teams = [], templates = [], role, onAction, onCreate, onCreateTemplate, onUpdateTemplate, onRemoveTemplate, onAddDependency, onRemoveDependency, onChecklistCreate, onChecklistUpdate, onChecklistRemove, busyTask, error, success }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [employeeId, setEmployeeId] = useState('')
  const [projectId, setProjectId] = useState('')
  const [templateId, setTemplateId] = useState('')
  const [priority, setPriority] = useState('MEDIUM')
  const [deadline, setDeadline] = useState('')
  const [templateName, setTemplateName] = useState('')
  const [templateTeamId, setTemplateTeamId] = useState('')
  const [templateTitle, setTemplateTitle] = useState('')
  const [templateDescription, setTemplateDescription] = useState('')
  const [templatePriority, setTemplatePriority] = useState('MEDIUM')
  const [templateChecklist, setTemplateChecklist] = useState('')
  const [editingTemplateId, setEditingTemplateId] = useState('')
  const [taskSearch, setTaskSearch] = useState('')
  const [taskStatus, setTaskStatus] = useState('')
  const [assigneeFilter, setAssigneeFilter] = useState('')
  const canCreate = managementRoles.has(role)
  const searchTerm = taskSearch.trim().toLocaleLowerCase()
  const filteredTasks = tasks.filter(task => {
    if (taskStatus && task.status !== taskStatus) return false
    if (assigneeFilter && task.assigned_to_id !== assigneeFilter) return false
    if (!searchTerm) return true
    const assignee = employees.find(employee => employee.id === task.assigned_to_id)
    return [task.title, task.description, task.assigned_to_name, assignee?.email, assignee?.employee_code]
      .filter(Boolean)
      .join(' ')
      .toLocaleLowerCase()
      .includes(searchTerm)
  })
  const hasTaskFilters = Boolean(taskSearch || taskStatus || assigneeFilter)
  const clearTaskFilters = () => {
    setTaskSearch('')
    setTaskStatus('')
    setAssigneeFilter('')
  }
  return <>
    <header className="page-heading"><div><p className="eyebrow">WORK IN MOTION</p><h1>Tasks</h1><p className="muted">Clear ownership, visible progress, and a proper finish.</p></div></header>
    {canCreate && <details className="create-panel"><summary><span className="create-plus">+</span><span><strong>Assign a task</strong><small>Use a saved template or enter the task details.</small></span></summary><form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onCreate({ ...(templateId ? { template_id: templateId } : {}), title, description, assigned_to_id: employeeId, project_id: projectId || null, priority, deadline: deadline ? new Date(deadline).toISOString() : null }); if (saved) { setTitle(''); setDescription(''); setDeadline(''); setProjectId(''); setTemplateId('') } }}>
      {templates.length > 0 && <label>Task template<select value={templateId} onChange={event => { const selected = event.target.value; const template = templates.find(item => item.id === selected); setTemplateId(selected); if (template) { setTitle(template.title); setDescription(template.description || ''); setPriority(template.priority) } }}><option value="">Start without a template</option>{templates.map(template => <option key={template.id} value={template.id}>{template.name} · {template.team_name}</option>)}</select></label>}
      <label>Task title<input value={title} onChange={event => setTitle(event.target.value)} required /></label>
      <label>Assignee<select value={employeeId} onChange={event => setEmployeeId(event.target.value)} required><option value="">Choose a person</option>{employees.map(employee => <option key={employee.id} value={employee.id}>{employee.first_name || employee.email} {employee.last_name || ''} · {employee.employee_code}</option>)}</select></label>
      <label>Priority<select value={priority} onChange={event => setPriority(event.target.value)}><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option></select></label>
      <label>Project (optional)<select value={projectId} onChange={event => setProjectId(event.target.value)}><option value="">No project</option>{projects.map(project => <option key={project.id} value={project.id}>{project.name} · {project.team_name}</option>)}</select></label>
      <label>Due date<input type="datetime-local" value={deadline} onChange={event => setDeadline(event.target.value)} /></label>
      <label className="wide-field">Description<textarea rows="2" value={description} onChange={event => setDescription(event.target.value)} /></label>
      <button className="button button-primary" disabled={!employeeId}>Assign task</button>
    </form></details>}
    {canCreate && <details className="create-panel template-panel"><summary><span className="create-plus">+</span><span><strong>Task templates</strong><small>Save repeatable task details and checklist steps for a team.</small></span><span className="count-chip">{templates.length} saved</span></summary>
      {templates.length > 0 && <ul className="template-list">{templates.map(template => <li key={template.id}><div><strong>{template.name}</strong><span>{template.team_name} · {template.checklist_items?.length || 0} checklist steps</span></div><div className="template-actions"><button type="button" className="text-button" onClick={() => { setEditingTemplateId(template.id); setTemplateName(template.name); setTemplateTeamId(template.team_id); setTemplateTitle(template.title); setTemplateDescription(template.description || ''); setTemplatePriority(template.priority); setTemplateChecklist((template.checklist_items || []).map(item => item.title).join('\n')) }}>Edit</button><button type="button" className="text-button danger-text" onClick={() => onRemoveTemplate(template.id)}>Remove</button></div></li>)}</ul>}
      <form className="create-form" onSubmit={async event => { event.preventDefault(); const values = { name: templateName.trim(), team_id: templateTeamId, title: templateTitle.trim(), description: templateDescription, priority: templatePriority, checklist_titles: templateChecklist.split(/[\n,]/).map(item => item.trim()).filter(Boolean) }; const saved = editingTemplateId ? await onUpdateTemplate(editingTemplateId, values) : await onCreateTemplate(values); if (saved) { setEditingTemplateId(''); setTemplateName(''); setTemplateTitle(''); setTemplateDescription(''); setTemplateChecklist('') } }}>
        <label>Template name<input value={templateName} onChange={event => setTemplateName(event.target.value)} required /></label>
        <label>Team<select value={templateTeamId} onChange={event => setTemplateTeamId(event.target.value)} required><option value="">Choose a team</option>{teams.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}</select></label>
        <label>Default task title<input value={templateTitle} onChange={event => setTemplateTitle(event.target.value)} required /></label>
        <label>Default priority<select value={templatePriority} onChange={event => setTemplatePriority(event.target.value)}><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option></select></label>
        <label className="wide-field">Task description<textarea rows="2" value={templateDescription} onChange={event => setTemplateDescription(event.target.value)} /></label>
        <label className="wide-field">Checklist steps<textarea rows="3" value={templateChecklist} onChange={event => setTemplateChecklist(event.target.value)} placeholder="One step per line or separated by commas" /></label>
        <button className="button button-secondary" disabled={!templateTeamId}>{editingTemplateId ? 'Update template' : 'Save template'}</button>{editingTemplateId && <button type="button" className="text-button" onClick={() => { setEditingTemplateId(''); setTemplateName(''); setTemplateTitle(''); setTemplateDescription(''); setTemplateChecklist('') }}>Cancel edit</button>}
      </form>
    </details>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    <div className="task-filter-panel" role="group" aria-label="Filter tasks">
      <label className="task-search-field">Search tasks<input type="search" value={taskSearch} onChange={event => setTaskSearch(event.target.value)} placeholder="Title, employee or ID" /></label>
      <label>Task status<select value={taskStatus} onChange={event => setTaskStatus(event.target.value)}><option value="">All statuses</option>{Object.entries(taskStatuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      {canCreate && <label>Employee filter<select aria-label="Employee filter" value={assigneeFilter} onChange={event => setAssigneeFilter(event.target.value)}><option value="">All employees</option>{employees.map(employee => <option key={employee.id} value={employee.id}>{[employee.first_name, employee.last_name].filter(Boolean).join(' ') || employee.email} · {employee.employee_code}</option>)}</select></label>}
      {hasTaskFilters && filteredTasks.length > 0 && <button className="button button-secondary clear-task-filters" onClick={clearTaskFilters}>Clear filters</button>}
    </div>
    <p className="task-result-count" role="status">Showing {filteredTasks.length} of {tasks.length} task{tasks.length === 1 ? '' : 's'}</p>
    {filteredTasks.length ? <ul className="task-list">{filteredTasks.map(task => <TaskCard key={task.id} task={task} tasks={tasks} role={role} onAction={onAction} onAddDependency={onAddDependency} onRemoveDependency={onRemoveDependency} onChecklistCreate={onChecklistCreate} onChecklistUpdate={onChecklistUpdate} onChecklistRemove={onChecklistRemove} busy={busyTask === task.id} />)}</ul>
      : tasks.length ? <div className="task-filter-empty"><strong>No tasks match these filters</strong><p>Try a different search or clear the filters to see all tasks.</p><button className="button button-secondary" onClick={clearTaskFilters}>Clear filters</button></div>
        : <EmptyState title="You're all caught up" detail="New assignments will show up here." />}
  </>
}

function TaskCard({ task, tasks, role, onAction, onAddDependency, onRemoveDependency, onChecklistCreate, onChecklistUpdate, onChecklistRemove, busy }) {
  const [evidence, setEvidence] = useState('')
  const [comment, setComment] = useState('')
  const [dependencyId, setDependencyId] = useState('')
  const [checklistTitle, setChecklistTitle] = useState('')
  const employee = role === 'EMPLOYEE'
  const canManage = managementRoles.has(role)
  const canReview = managementRoles.has(role) && role !== 'EMPLOYEE' && task.status === 'SUBMITTED_FOR_REVIEW'
  const canSubmit = employee && ['IN_PROGRESS', 'REJECTED'].includes(task.status)
  const dependencies = task.dependencies || []
  const checklistItems = task.checklist_items || []
  const completedChecklistCount = checklistItems.filter(item => item.is_completed).length
  const checklistComplete = completedChecklistCount === checklistItems.length
  const canManageChecklist = canManage && task.status === 'ASSIGNED'
  const canUpdateChecklist = employee && ['ACCEPTED', 'IN_PROGRESS', 'REJECTED'].includes(task.status)
  const candidates = canManage && task.project_id && task.status === 'ASSIGNED'
    ? tasks.filter(item => item.project_id === task.project_id && item.id !== task.id && item.status !== 'CANCELLED' && !dependencies.some(dependency => dependency.depends_on_id === item.id))
    : []
  let action = null
  if (employee && task.status === 'ASSIGNED') action = ['accept', 'Accept task']
  if (employee && task.status === 'ACCEPTED') action = ['start', 'Start task']
  return <li className="task-card"><div className="task-card-top"><div><span className={`priority-dot priority-${task.priority.toLowerCase()}`} /> <span className="priority-label">{task.priority} PRIORITY</span></div><span className={`status-pill status-${task.status.toLowerCase()}`}>{taskStatuses[task.status] || task.status}</span></div><h2>{task.title}</h2>{task.description && <p className="task-description">{task.description}</p>}<div className="task-meta"><span>Owner <strong>{task.assigned_to_name || (employee ? 'You' : 'Assigned employee')}</strong></span>{task.deadline && <span>Due <strong>{new Date(task.deadline).toLocaleDateString()}</strong></span>}</div>
    {task.project_name && <p className="task-project-label">Project <strong>{task.project_name}</strong></p>}
    {(checklistItems.length > 0 || canManageChecklist) && <section className="task-checklist" aria-label={`Checklist for ${task.title}`}>
      <div className="task-checklist-heading"><h3>Checklist</h3><span>{completedChecklistCount}/{checklistItems.length} complete</span></div>
      {checklistItems.length > 0 ? <ul>{checklistItems.map(item => <li key={item.id}>
        {canUpdateChecklist
          ? <label><input type="checkbox" aria-label={`Complete checklist item: ${item.title}`} checked={item.is_completed} onChange={event => onChecklistUpdate(task.id, item.id, event.target.checked)} /><span>{item.title}</span></label>
          : <span className={item.is_completed ? 'checklist-item-complete' : ''}>{item.is_completed ? '✓ ' : '○ '}{item.title}</span>}
        {canManageChecklist && <button className="dependency-remove" aria-label={`Remove checklist item: ${item.title}`} onClick={() => onChecklistRemove(task.id, item.id)}>Remove</button>}
      </li>)}</ul> : <p className="task-checklist-empty">No checklist items yet.</p>}
      {canManageChecklist && <details className="checklist-add"><summary>Add checklist item</summary><form className="dependency-add-form" onSubmit={event => { event.preventDefault(); if (checklistTitle.trim()) { onChecklistCreate(task.id, checklistTitle.trim()); setChecklistTitle('') } }}>
        <label>Checklist item title<input value={checklistTitle} onChange={event => setChecklistTitle(event.target.value)} required /></label>
        <button className="button button-secondary" disabled={!checklistTitle.trim()}>Save checklist item</button>
      </form></details>}
    </section>}
    {(dependencies.length > 0 || candidates.length > 0) && <section className="task-dependency-section" aria-label={`Prerequisites for ${task.title}`}>
      {dependencies.length > 0 && <><h3>Prerequisites</h3><ul className="task-dependency-list">{dependencies.map(dependency => <li key={dependency.id}>
        <span>{dependency.depends_on_title}</span><span className={`status-pill status-${(dependency.depends_on_status || '').toLowerCase()}`}>{taskStatuses[dependency.depends_on_status] || dependency.depends_on_status}</span>
        {canManage && task.status === 'ASSIGNED' && <button className="dependency-remove" aria-label={`Remove prerequisite ${dependency.depends_on_title}`} onClick={() => onRemoveDependency(task.id, dependency.id)}>Remove</button>}
      </li>)}</ul></>}
      {task.blocked_by_dependencies && <p className="task-blocked-note" role="status">Waiting for {task.unmet_dependency_count} prerequisite task{task.unmet_dependency_count === 1 ? '' : 's'} to be approved.</p>}
      {candidates.length > 0 && <form className="dependency-add-form" onSubmit={event => { event.preventDefault(); if (dependencyId) { onAddDependency(task.id, dependencyId); setDependencyId('') } }}>
        <label>Prerequisite<select aria-label={`Prerequisite for ${task.title}`} value={dependencyId} onChange={event => setDependencyId(event.target.value)}><option value="">Choose a task</option>{candidates.map(candidate => <option key={candidate.id} value={candidate.id}>{candidate.title}</option>)}</select></label>
        <button className="button button-secondary" disabled={!dependencyId}>Add dependency</button>
      </form>}
    </section>}
    <TaskJourney task={task} role={role} />
    {action && <button className="button button-secondary" disabled={busy || (action[0] === 'start' && task.blocked_by_dependencies)} onClick={() => onAction(task.id, action[0])}>{busy ? 'Saving…' : action[1]}</button>}
    {canSubmit && !checklistComplete && <p className="task-blocked-note">Complete all checklist items before submitting.</p>}
    {canSubmit && <form className="evidence-form" onSubmit={async event => { event.preventDefault(); const saved = await onAction(task.id, 'submit', { evidence }); if (saved) setEvidence('') }}><label htmlFor={`evidence-${task.id}`}>Completion evidence</label><textarea id={`evidence-${task.id}`} value={evidence} onChange={event => setEvidence(event.target.value)} placeholder="Link a deliverable or describe what you completed" required /><button className="button button-primary" disabled={busy || !evidence.trim() || !checklistComplete}>{busy ? 'Submitting…' : 'Submit for review'}</button></form>}
    {canReview && task.latest_evidence && <section className="review-evidence"><h3>Employee completion evidence</h3><p>{task.latest_evidence}</p></section>}
    {canReview && <form className="review-form" onSubmit={event => event.preventDefault()}><label htmlFor={`comment-${task.id}`}>Review note <span>(optional)</span></label><input id={`comment-${task.id}`} value={comment} onChange={event => setComment(event.target.value)} placeholder="Add a short note" /><div className="review-actions"><button className="button button-secondary" disabled={busy} onClick={() => onAction(task.id, 'approve', { comment })}>Approve</button><button className="button button-danger" disabled={busy} onClick={() => onAction(task.id, 'reject', { comment })}>Request changes</button></div></form>}
  </li>
}

function TaskJourney({ task, role }) {
  if (task.status === 'CANCELLED') return <p className="task-progress-note">This task is closed because it was cancelled.</p>

  const stages = [
    ['ASSIGNED', 'Assigned'],
    ['ACCEPTED', 'Accepted'],
    ['IN_PROGRESS', 'In progress'],
    ['SUBMITTED_FOR_REVIEW', 'Needs review'],
    ['APPROVED', 'Approved'],
  ]
  const progressStatus = task.status === 'REJECTED' ? 'IN_PROGRESS' : task.status
  const currentIndex = Math.max(0, stages.findIndex(([status]) => status === progressStatus))
  const currentLabel = task.status === 'REJECTED' ? 'Changes requested' : stages[currentIndex][1]
  const rejectionMessage = role === 'EMPLOYEE'
    ? 'Changes requested. Update your work and submit new evidence to your manager.'
    : 'Changes requested. Waiting for the employee to submit updated evidence.'

  return <div className="task-journey">
    <ol className="task-progress" aria-label={`Task progress for ${task.title}`}>
      {stages.map(([status, label], index) => <li key={status} className={index < currentIndex ? 'is-done' : index === currentIndex ? 'is-current' : ''} aria-current={index === currentIndex ? 'step' : undefined}>
        <span className="task-progress-marker" aria-hidden="true">{index < currentIndex ? '✓' : index + 1}</span>
        <span>{label}</span>
      </li>)}
    </ol>
    <p className="task-progress-note">{task.status === 'REJECTED' ? rejectionMessage : `Current step: ${currentLabel}`}</p>
  </div>
}

export function PeopleView({ employees, memberships = [], invitations = [], teams = [], lifecycleChecklists = [], lifecycleTemplates = [], organizationName = 'WorkSphere', currentUserEmail = '', auditExportHref, role, onCreate, onResetPassword, onLifecycleCreate, onLifecycleTemplateCreate, onLifecycleItemUpdate, onOffboardEmployee, onAddMember, onInvite, onCancelInvitation, onResendInvitation, error, success, busy }) {
  const [userId, setUserId] = useState('')
  const [memberEmail, setMemberEmail] = useState('')
  const [code, setCode] = useState('')
  const [designation, setDesignation] = useState('')
  const [employeeTeam, setEmployeeTeam] = useState(teams.length === 1 ? teams[0].id : '')
  const [employeeFirstName, setEmployeeFirstName] = useState('')
  const [employeeLastName, setEmployeeLastName] = useState('')
  const [employeePassword, setEmployeePassword] = useState('')
  const [employeeSearch, setEmployeeSearch] = useState('')
  const [employeeStatus, setEmployeeStatus] = useState('')
  const [invitationEmail, setInvitationEmail] = useState('')
  const [invitationTeam, setInvitationTeam] = useState('')
  const [invitationRole, setInvitationRole] = useState('EMPLOYEE')
  const [invitationDesignation, setInvitationDesignation] = useState('')
  const [createdInvitation, setCreatedInvitation] = useState(null)
  const [lifecycleEmployee, setLifecycleEmployee] = useState('')
  const [lifecycleKind, setLifecycleKind] = useState('ONBOARDING')
  const [lifecycleTemplateId, setLifecycleTemplateId] = useState('')
  const [lifecycleTemplateName, setLifecycleTemplateName] = useState('')
  const [lifecycleTemplateKind, setLifecycleTemplateKind] = useState('ONBOARDING')
  const [lifecycleTemplateTitles, setLifecycleTemplateTitles] = useState('')
  const [printingEmployeeId, setPrintingEmployeeId] = useState('')
  const [credentialEmployee, setCredentialEmployee] = useState('')
  const [credentialPassword, setCredentialPassword] = useState('')
  const [credentialPasswordConfirmation, setCredentialPasswordConfirmation] = useState('')
  const canCreate = adminRoles.has(role)
  const isManager = role === 'MANAGER'
  const invitationRoles = adminRoles.has(role)
    ? [
      { value: 'EMPLOYEE', label: 'Employee' },
      ...(role === 'COMPANY_ADMIN' ? [{ value: 'MANAGER', label: 'Manager' }] : []),
      { value: 'TEAM_LEAD', label: 'Team lead' },
      ...(role === 'COMPANY_ADMIN' || role === 'HR_ADMIN' ? [{ value: 'HR_ADMIN', label: 'HR admin' }] : []),
      ...(role === 'COMPANY_ADMIN' ? [{ value: 'COMPANY_ADMIN', label: 'Company admin' }] : []),
    ]
    : role === 'MANAGER'
      ? [{ value: 'HR_ADMIN', label: 'HR admin' }, { value: 'TEAM_LEAD', label: 'Team lead' }, { value: 'EMPLOYEE', label: 'Employee' }]
      : [{ value: 'EMPLOYEE', label: 'Employee' }]
  const invitationNeedsTeam = ['MANAGER', 'TEAM_LEAD', 'EMPLOYEE'].includes(invitationRole)
  const invitationTeams = teams.filter(team => invitationRole === 'MANAGER' ? !team.manager_id : invitationRole === 'TEAM_LEAD' ? !team.team_lead_id : true)
  const canAddEmployees = canCreate || isManager
  const profiled = new Set(employees.map(employee => employee.user_id))
  const availableAccounts = memberships.filter(member => member.is_active && member.role === 'EMPLOYEE' && !profiled.has(member.user_id))
  const searchTerm = employeeSearch.trim().toLocaleLowerCase()
  const filteredEmployees = employees.filter(employee => {
    if (employeeStatus && employee.status !== employeeStatus) return false
    if (!searchTerm) return true
    return [employee.first_name, employee.last_name, employee.email, employee.employee_code, employee.designation]
      .filter(Boolean)
      .join(' ')
      .toLocaleLowerCase()
      .includes(searchTerm)
  })
  const hasEmployeeFilters = Boolean(employeeSearch || employeeStatus)
  const clearEmployeeFilters = () => {
    setEmployeeSearch('')
    setEmployeeStatus('')
  }
  return <>
    <header className="page-heading"><div><p className="eyebrow">YOUR TEAM</p><h1>Employees</h1><p className="muted">A current view of employees in this organization.</p></div><span className="count-chip">{employees.length} employees</span></header>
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
    {isManager && <details className="create-panel"><summary><span className="create-plus">+</span><span><strong>Create employee account</strong><small>Create the employee login, set an initial password and add an employee ID.</small></span></summary><form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onCreate({ email: memberEmail.trim(), password: employeePassword, first_name: employeeFirstName.trim(), last_name: employeeLastName.trim(), designation, team_id: employeeTeam || null }); if (saved) { setMemberEmail(''); setEmployeePassword(''); setEmployeeFirstName(''); setEmployeeLastName(''); setDesignation('') } }}>
      <label>Employee email / login ID<input type="email" autoComplete="email" value={memberEmail} onChange={event => setMemberEmail(event.target.value)} required /></label>
      <label>First name<input autoComplete="given-name" value={employeeFirstName} onChange={event => setEmployeeFirstName(event.target.value)} /></label>
      <label>Last name<input autoComplete="family-name" value={employeeLastName} onChange={event => setEmployeeLastName(event.target.value)} /></label>
      <label>Initial password<input type="password" autoComplete="new-password" minLength="12" value={employeePassword} onChange={event => setEmployeePassword(event.target.value)} required /><small>At least 12 characters. Give it to the employee securely; the app will not show it again.</small></label>
      <label>Designation<input value={designation} onChange={event => setDesignation(event.target.value)} /></label>
      {!teams.length && <p className="muted">No teams exist yet. The first employee will be added to a new General team.</p>}
      {teams.length > 1 && <label>Team<select aria-label="Employee managed team" value={employeeTeam} onChange={event => setEmployeeTeam(event.target.value)} required><option value="">Choose a team</option>{teams.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}</select></label>}
      <button className="button button-primary" disabled={busy || (teams.length > 1 && !employeeTeam) || employeePassword.length < 12}>{busy ? 'Creating employee account…' : 'Create employee account'}</button>
    </form></details>}
    <details className="create-panel invitation-panel"><summary><span className="create-plus">+</span><span><strong>Create role access</strong><small>Invite a person to this organization with access that matches their role.</small></span></summary>
      <form className="create-form" onSubmit={async event => {
        event.preventDefault()
        const saved = await onInvite({ email: invitationEmail.trim(), role: invitationRole, team_id: invitationTeam || null, designation: invitationDesignation.trim() })
        if (saved) { setCreatedInvitation(saved); setInvitationEmail(''); setInvitationDesignation(''); if (!adminRoles.has(role)) setInvitationTeam('') }
      }}>
        <label>Invitation email<input aria-label="Invitation email" type="email" value={invitationEmail} onChange={event => setInvitationEmail(event.target.value)} required /></label>
        <label>Invitation role<select aria-label="Invitation role" value={invitationRole} onChange={event => { setInvitationRole(event.target.value); setCreatedInvitation(null); if (!['MANAGER', 'TEAM_LEAD', 'EMPLOYEE'].includes(event.target.value)) setInvitationTeam('') }}>
          {invitationRoles.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select></label>
        {invitationRole === 'HR_ADMIN' && <p className="role-access-note">HR Admin has organization-wide access to employee records and HR workflows.</p>}
        <label>Invitation team<select aria-label="Invitation team" required={invitationNeedsTeam} value={invitationTeam} onChange={event => setInvitationTeam(event.target.value)}><option value="">{invitationNeedsTeam ? 'Choose a team (required)' : 'No team needed for this role'}</option>{invitationTeams.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}</select>{invitationNeedsTeam && <small className="form-help">Choose a team to enable the invitation button.</small>}{invitationNeedsTeam && !invitationTeams.length && <small className="form-help form-help-error">No available team for this role. Create or free a team assignment first.</small>}</label>
        <label>Invitation designation<input aria-label="Invitation designation" value={invitationDesignation} onChange={event => setInvitationDesignation(event.target.value)} /></label>
        <button className="button button-primary" disabled={busy || !invitationEmail.trim() || (invitationNeedsTeam && !invitationTeam) || (invitationRole === 'MANAGER' && !invitationTeams.length) || (invitationRole === 'TEAM_LEAD' && !invitationTeams.length)}>Create access invitation</button>
      </form>
    </details>
    {createdInvitation?.invitation_url && <section className="invitation-share-card" aria-labelledby="invitation-link-title" role="status"><div><p className="eyebrow">SECURE INVITE LINK</p><h2 id="invitation-link-title">Share with {createdInvitation.email}</h2><p>Anyone with this link can accept the invite. It expires in seven days; share it only with the intended person.</p>{createdInvitation.email_delivery_ready === false && <p className="form-help-error">Email delivery is not configured on the server. Copy this link and send it to the invitee; add Gmail SMTP settings in Vercel to enable email delivery.</p>}</div><div className="invitation-share-actions"><input aria-label="Secure invitation link" readOnly value={createdInvitation.invitation_url} onFocus={event => event.target.select()} /><button className="button button-secondary" onClick={async () => { try { await navigator.clipboard.writeText(createdInvitation.invitation_url) } catch { document.querySelector('[aria-label="Secure invitation link"]')?.select() } }}>Copy link</button></div></section>}
    {invitations.length > 0 && <section className="report-panel invitation-list" aria-labelledby="invitation-list-title"><div className="section-heading"><div><h2 id="invitation-list-title">Employee invitations</h2><p>{invitations.filter(invitation => invitation.status === 'PENDING').length} pending</p></div></div>
      <ul className="automation-rule-list">{invitations.map(invitation => <li key={invitation.id}><div><strong>{invitation.email}</strong><small>{roleNames[invitation.role] || invitation.role} · {invitation.team_name || 'No team'} · {invitation.status}</small></div>
        {invitation.status === 'PENDING' && <div className="automation-rule-actions"><button className="button button-secondary" disabled={busy} onClick={async () => { const fresh = await onResendInvitation(invitation); if (fresh) setCreatedInvitation(fresh) }}>Create fresh link</button><button className="button button-secondary" disabled={busy} onClick={() => onCancelInvitation(invitation)}>Cancel</button></div>}
      </li>)}</ul>
    </section>}
    {canCreate && <section className="report-panel invitation-list lifecycle-panel" aria-labelledby="lifecycle-title">
      <div className="section-heading"><div><h2 id="lifecycle-title">Onboarding and offboarding</h2><p>Track HR steps for employee transitions. Completing a checklist does not change account access.</p></div></div>
      <form className="create-form lifecycle-create" onSubmit={async event => { event.preventDefault(); const saved = await onLifecycleCreate({ employee: lifecycleEmployee, kind: lifecycleKind, ...(lifecycleTemplateId ? { template: lifecycleTemplateId } : {}) }); if (saved) { setLifecycleEmployee(''); setLifecycleTemplateId('') } }}>
        <label>Employee<select value={lifecycleEmployee} onChange={event => setLifecycleEmployee(event.target.value)} required><option value="">Choose an employee</option>{employees.map(employee => <option key={employee.id} value={employee.id}>{employee.first_name || employee.email} · {employee.employee_code}</option>)}</select></label>
        <label>Checklist type<select value={lifecycleKind} onChange={event => { setLifecycleKind(event.target.value); setLifecycleTemplateId('') }}><option value="ONBOARDING">Onboarding</option><option value="OFFBOARDING">Offboarding</option></select></label>
        <label>Checklist template<select value={lifecycleTemplateId} onChange={event => setLifecycleTemplateId(event.target.value)}><option value="">Use built-in steps</option>{lifecycleTemplates.filter(template => template.kind === lifecycleKind).map(template => <option key={template.id} value={template.id}>{template.name}</option>)}</select></label>
        <button className="button button-primary" disabled={busy || !lifecycleEmployee}>Create checklist</button>
      </form>
      <details className="create-panel lifecycle-template-panel"><summary><span className="create-plus">+</span><span><strong>Create reusable checklist template</strong><small>Save organization-specific steps for later onboarding or offboarding checklists.</small></span></summary>
        <form className="create-form" onSubmit={async event => { event.preventDefault(); const saved = await onLifecycleTemplateCreate({ name: lifecycleTemplateName.trim(), kind: lifecycleTemplateKind, checklist_titles: lifecycleTemplateTitles.split('\n').map(title => title.trim()).filter(Boolean) }); if (saved) { setLifecycleTemplateName(''); setLifecycleTemplateTitles('') } }}>
          <label>Template name<input value={lifecycleTemplateName} onChange={event => setLifecycleTemplateName(event.target.value)} maxLength={120} required /></label>
          <label>Template type<select value={lifecycleTemplateKind} onChange={event => setLifecycleTemplateKind(event.target.value)}><option value="ONBOARDING">Onboarding</option><option value="OFFBOARDING">Offboarding</option></select></label>
          <label>Checklist steps<textarea value={lifecycleTemplateTitles} onChange={event => setLifecycleTemplateTitles(event.target.value)} placeholder="One step per line" required /></label>
          <button className="button button-secondary" disabled={busy || !lifecycleTemplateName.trim() || !lifecycleTemplateTitles.trim()}>Save template</button>
        </form>
      </details>
      {lifecycleTemplates.length > 0 && <ul className="lifecycle-template-list" aria-label="Saved lifecycle templates">{lifecycleTemplates.map(template => <li key={template.id}><strong>{template.name}</strong><span>{template.kind === 'ONBOARDING' ? 'Onboarding' : 'Offboarding'} · {template.checklist_titles.length} steps</span></li>)}</ul>}
      {lifecycleChecklists.length ? <ul className="automation-rule-list lifecycle-list">{lifecycleChecklists.map(checklist => { const employee = employees.find(item => item.id === checklist.employee); return <li key={checklist.id} className="lifecycle-checklist"><div><strong>{checklist.employee_name} · {checklist.kind === 'ONBOARDING' ? 'Onboarding' : 'Offboarding'}</strong><small>{checklist.status === 'COMPLETED' ? 'Completed' : `${checklist.items.filter(item => item.is_complete).length} of ${checklist.items.length} steps done`}</small><div className="lifecycle-items">{checklist.items.map(item => <label key={item.id}><input type="checkbox" checked={item.is_complete} disabled={busy} onChange={event => onLifecycleItemUpdate(checklist.id, item.id, event.target.checked)} />{item.title}{item.is_required ? ' · Required' : ''}</label>)}</div>{checklist.kind === 'OFFBOARDING' && checklist.status === 'COMPLETED' && employee?.status === 'ACTIVE' && <button type="button" className="button button-danger" disabled={busy} onClick={() => onOffboardEmployee(employee.id, checklist.id)}>Complete offboarding and deactivate access</button>}</div></li> })}</ul> : <p className="muted">No onboarding or offboarding checklists yet.</p>}
    </section>}
    {canCreate && <section className="report-panel audit-export-panel" aria-labelledby="audit-export-title"><div><h2 id="audit-export-title">Organization audit history</h2><p>Download the organization-scoped audit event history as CSV.</p></div><a className="button button-secondary" href={auditExportHref}>Export audit history</a></section>}
    {error && <p role="alert" className="inline-error">{error}</p>}{success && <p role="status" className="inline-success">{success}</p>}
    <div className="employee-filter-panel" role="group" aria-label="Filter employees">
      <label>Search employees<input aria-label="Search employees" type="search" value={employeeSearch} onChange={event => setEmployeeSearch(event.target.value)} placeholder="Name, email or employee ID" /></label>
      <label>Employee status<select aria-label="Employee status" value={employeeStatus} onChange={event => setEmployeeStatus(event.target.value)}><option value="">All statuses</option><option value="ACTIVE">Active</option><option value="INACTIVE">Inactive</option></select></label>
      {hasEmployeeFilters && filteredEmployees.length > 0 && <button className="button button-secondary" onClick={clearEmployeeFilters}>Clear filters</button>}
    </div>
    <p className="employee-result-count" role="status">Showing {filteredEmployees.length} of {employees.length} employee{employees.length === 1 ? '' : 's'}</p>
    {printingEmployeeId && (() => { const employee = employees.find(item => item.id === printingEmployeeId); return employee && <section className="employee-id-card" aria-label="Employee ID card"><div className="employee-id-card-brand">{organizationName} · Employee</div><div className="employee-id-card-avatar">{(employee.first_name || employee.email || '?').slice(0, 1).toUpperCase()}</div><h2>{[employee.first_name, employee.last_name].filter(Boolean).join(' ') || employee.email}</h2><p>{employee.designation || 'Employee'}</p><dl><div><dt>Employee ID</dt><dd>{employee.employee_code}</dd></div><div><dt>Organization</dt><dd>{organizationName}</dd></div></dl><div className="employee-id-card-actions"><button className="button button-primary" onClick={() => window.print()}>Print ID card</button><button className="button button-secondary" onClick={() => setPrintingEmployeeId('')}>Close</button></div></section> })()}
    {filteredEmployees.length ? <div className="table-wrap"><table><thead><tr><th scope="col">Employee</th><th scope="col">Employee code</th><th scope="col">Role</th><th scope="col">Status</th><th scope="col">ID card</th>{isManager && <th scope="col">Access</th>}</tr></thead><tbody>{filteredEmployees.map(employee => <tr key={employee.id}><td><span className="table-person"><span className="person-avatar">{(employee.first_name || employee.email || '?').slice(0, 1).toUpperCase()}</span><span><strong>{[employee.first_name, employee.last_name].filter(Boolean).join(' ') || employee.email}</strong><small>{employee.email}</small></span></span></td><td>{employee.employee_code}</td><td>{employee.designation || '—'}</td><td><span className={`status-pill status-${employee.status.toLowerCase()}`}>{employee.status === 'ACTIVE' ? 'Active' : 'Inactive'}</span></td><td><button className="text-button" onClick={() => setPrintingEmployeeId(employee.id)}>View / print</button></td>{isManager && <td>{employee.email !== currentUserEmail && <button className="text-button" onClick={() => { setCredentialEmployee(employee.id); setCredentialPassword(''); setCredentialPasswordConfirmation('') }}>Set password</button>}</td>}</tr>)}</tbody></table></div>
      : employees.length ? <div className="task-filter-empty"><strong>No employees match these filters</strong><p>Try a different search or clear the filters to show everyone in your scope.</p><button className="button button-secondary" onClick={clearEmployeeFilters}>Clear filters</button></div>
        : <EmptyState title="No employee profiles yet" detail={canAddEmployees ? 'Add an employee to your team to get started.' : 'Create profiles after adding verified accounts to your organization.'} />}
    {isManager && credentialEmployee && <section className="report-panel employee-password-panel" aria-labelledby="employee-password-title"><div className="section-heading"><div><h2 id="employee-password-title">Set employee password</h2><p>{employees.find(item => item.id === credentialEmployee)?.email} · Existing sessions will be signed out.</p></div><button type="button" className="button button-secondary" onClick={() => { setCredentialEmployee(''); setCredentialPassword(''); setCredentialPasswordConfirmation('') }}>Cancel</button></div><form className="create-form" onSubmit={async event => { event.preventDefault(); if (credentialPassword !== credentialPasswordConfirmation) return; const saved = await onResetPassword(credentialEmployee, credentialPassword); if (saved) { setCredentialEmployee(''); setCredentialPassword(''); setCredentialPasswordConfirmation('') } }}><label>New password<input type="password" autoComplete="new-password" minLength="12" value={credentialPassword} onChange={event => setCredentialPassword(event.target.value)} required /></label><label>Confirm new password<input type="password" autoComplete="new-password" minLength="12" value={credentialPasswordConfirmation} onChange={event => setCredentialPasswordConfirmation(event.target.value)} required /></label>{credentialPasswordConfirmation && credentialPassword !== credentialPasswordConfirmation && <p role="alert" className="form-error">Passwords do not match.</p>}<button className="button button-primary" disabled={busy || credentialPassword.length < 12 || credentialPassword !== credentialPasswordConfirmation}>Update password</button></form></section>}
  </>
}

export function LoadingState() {
  return <div className="loading-state" role="status" aria-label="Loading workspace"><span /><span /><span /></div>
}

export function EmptyState({ title, detail }) {
  return <div className="empty-state"><span className="empty-mark" aria-hidden="true">↗</span><h3>{title}</h3><p>{detail}</p></div>
}
