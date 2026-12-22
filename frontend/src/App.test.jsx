import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App.jsx'
import * as api from './api.js'

vi.mock('./api.js', () => ({
  login: vi.fn(), listOrganizations: vi.fn(), createOrganization: vi.fn(), createMembership: vi.fn(), loadWorkspace: vi.fn(),
  getAnalyticsSummary: vi.fn(), listNotifications: vi.fn(), markNotificationRead: vi.fn(), restoreSession: vi.fn(),
  openNotificationSocket: vi.fn(),
  listEmployees: vi.fn(), listTasks: vi.fn(), createEmployee: vi.fn(), createTask: vi.fn(),
  performTaskAction: vi.fn(), logout: vi.fn(), getSession: vi.fn(() => null), saveSession: vi.fn(), clearSession: vi.fn(),
}))

const organization = { id: 'org-1', name: 'Northstar Studio', membership_role: 'MANAGER' }
const employee = { id: 'emp-1', email: 'sam@example.com', employee_code: 'E-104', designation: 'Designer', status: 'ACTIVE' }
const task = { id: 'task-1', title: 'Prepare launch review', status: 'ASSIGNED', priority: 'HIGH', assigned_to_id: 'emp-1', assigned_to_name: 'Sam Rivera' }

beforeEach(() => {
  vi.clearAllMocks()
  api.login.mockResolvedValue({ access: 'access-token', refresh: 'refresh-token' })
  api.restoreSession.mockResolvedValue(null)
  api.listOrganizations.mockResolvedValue([organization])
  api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [task], memberships: [] })
  api.getAnalyticsSummary.mockResolvedValue({
    people_count: 3, total_tasks: 7, pending_approvals: 2, active_sessions: 1,
    completed_session_seconds: 3600, application_seconds: 1800, idle_seconds: 300,
    task_counts: { ASSIGNED: 2, APPROVED: 5 }, application_categories: { DEVELOPMENT: 1800 },
  })
  api.listNotifications.mockResolvedValue({ unread_count: 0, results: [] })
  api.openNotificationSocket.mockReturnValue(null)
  api.createTask.mockResolvedValue(task)
  api.markNotificationRead.mockResolvedValue({ id: 'notice-1', read_at: '2026-12-22T10:00:00Z' })
  api.performTaskAction.mockResolvedValue({ ...task, status: 'ACCEPTED' })
})

describe('WorkSphere web app', () => {
  it('logs in and renders live organization task data', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('Northstar Studio')).toBeInTheDocument()
    expect(await screen.findByText('Prepare launch review')).toBeInTheDocument()
    expect(api.login).toHaveBeenCalledWith('manager@example.com', 'Secret-passphrase-22!')
    expect(api.loadWorkspace).toHaveBeenCalledWith('access-token', 'org-1')
  })

  it('gives managers an employee-by-employee task tracking overview', async () => {
    api.loadWorkspace.mockResolvedValue({ employees: [employee], tasks: [task], memberships: [] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))

    expect(await screen.findByRole('heading', { name: /employee work tracking/i })).toBeInTheDocument()
    expect(await screen.findByText('Sam Rivera')).toBeInTheDocument()
    expect(await screen.findByText('Prepare launch review')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /assign work/i })).toBeInTheDocument()
  })

  it('lets a manager assign work with an employee, priority, and due date', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    await user.click(screen.getByText('Assign a task'))
    await user.type(screen.getByLabelText('Task title'), 'Prepare deployment checklist')
    await user.selectOptions(screen.getByLabelText('Assignee'), 'emp-1')
    await user.selectOptions(screen.getByLabelText('Priority'), 'HIGH')
    await user.type(screen.getByLabelText('Due date'), '2026-12-30T17:00')
    await user.click(screen.getByRole('button', { name: 'Assign task' }))

    await waitFor(() => expect(api.createTask).toHaveBeenCalledWith('access-token', 'org-1', expect.objectContaining({
      title: 'Prepare deployment checklist',
      assigned_to_id: 'emp-1',
      priority: 'HIGH',
      deadline: new Date('2026-12-30T17:00').toISOString(),
    })))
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
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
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
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Tasks' }))
    await user.click(await screen.findByRole('button', { name: /accept task/i }))
    await waitFor(() => expect(api.performTaskAction).toHaveBeenCalledWith('access-token', 'org-1', 'task-1', 'accept'))
    expect(await screen.findByText('Accepted', { exact: true })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /people/i })).not.toBeInTheDocument()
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
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Approvals' }))
    expect(await screen.findByText('Deployment checklist is attached.')).toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(api.performTaskAction).toHaveBeenCalledWith('access-token', 'org-1', 'task-1', 'approve', { comment: '' }))
  })

  it('loads real manager analytics when the Reports view is opened', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Reports' }))

    expect(await screen.findByRole('heading', { name: 'Reports' })).toBeInTheDocument()
    expect(await screen.findByText('1h 0m')).toBeInTheDocument()
    expect(api.getAnalyticsSummary).toHaveBeenCalledWith('access-token', 'org-1', 30)
    expect(screen.getByLabelText('Report period')).toHaveValue('30')
  })

  it('reloads the manager report when its date range changes', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    await screen.findByText('Northstar Studio')
    await user.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Reports' }))
    await screen.findByRole('heading', { name: 'Reports' })

    await user.selectOptions(screen.getByLabelText('Report period'), '7')

    await waitFor(() => expect(api.getAnalyticsSummary).toHaveBeenLastCalledWith('access-token', 'org-1', 7))
  })

  it('shows the inbox and marks a notification read through the API', async () => {
    api.listNotifications.mockResolvedValue({ unread_count: 1, results: [
      { id: 'notice-1', kind: 'TASK_ASSIGNED', title: 'A task was assigned to you', body: 'Prepare a report', read_at: null },
    ] })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'manager@example.com')
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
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
    await user.type(screen.getByLabelText(/password/i), 'Secret-passphrase-22!')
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

  it('shows a useful API error when sign in fails', async () => {
    api.login.mockRejectedValue(new Error('Email or password is incorrect.'))
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText(/email address/i), 'wrong@example.com')
    await user.type(screen.getByLabelText(/password/i), 'wrong-password')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.')
  })
})
