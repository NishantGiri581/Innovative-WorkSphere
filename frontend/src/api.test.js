import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession, createMembership, getAnalyticsSummary, getSession, listNotifications, markNotificationRead, openNotificationSocket, listOrganizations, listTasks, login, logout, performTaskAction, restoreSession, saveSession } from './api.js'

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
      headers: expect.objectContaining({ Authorization: 'Bearer access-1' }),
    }))
  })

  it('posts assigned employee transitions to the task API', async () => {
    fetch.mockResolvedValue(jsonResponse({ id: 'task-1', status: 'ACCEPTED' }))
    await expect(performTaskAction('access-1', 'org-1', 'task-1', 'accept')).resolves.toMatchObject({ status: 'ACCEPTED' })
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/org-1/tasks/task-1/accept/', expect.objectContaining({
      method: 'POST',
      headers: expect.objectContaining({ Authorization: 'Bearer access-1' }),
    }))
  })

  it('follows pagination links so workspace lists and metrics use all API records', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ count: 2, next: 'http://localhost/api/v1/organizations/org-1/tasks/?page=2', results: [{ id: 'task-1' }] }))
      .mockResolvedValueOnce(jsonResponse({ count: 2, next: null, results: [{ id: 'task-2' }] }))
    await expect(listTasks('access-1', 'org-1')).resolves.toEqual([{ id: 'task-1' }, { id: 'task-2' }])
    expect(fetch).toHaveBeenNthCalledWith(2, 'http://localhost/api/v1/organizations/org-1/tasks/?page=2', expect.any(Object))
  })

  it('adds an existing verified account as an employee organization member', async () => {
    fetch.mockResolvedValue(jsonResponse({ id: 'membership-1', user_id: 'user-1', role: 'EMPLOYEE', is_active: true }))
    await createMembership('access-1', 'org-1', 'person@example.com')
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/org-1/memberships/', expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ email: 'person@example.com', role: 'EMPLOYEE', is_active: true }),
    }))
  })

  it('loads the tenant analytics summary from the real API', async () => {
    fetch.mockResolvedValue(jsonResponse({ people_count: 4, total_tasks: 9 }))
    await expect(getAnalyticsSummary('access-1', 'org-1', 7)).resolves.toMatchObject({ people_count: 4 })
    expect(fetch).toHaveBeenCalledWith('/api/v1/organizations/org-1/analytics/summary/?period_days=7', expect.objectContaining({
      headers: expect.objectContaining({ Authorization: 'Bearer access-1' }),
    }))
  })

  it('loads and marks only organization notification records through the API', async () => {
    fetch
      .mockResolvedValueOnce(jsonResponse({ unread_count: 1, results: [{ id: 'notice-1' }] }))
      .mockResolvedValueOnce(jsonResponse({ id: 'notice-1', read_at: '2026-12-22T10:00:00Z' }))
    const inbox = await listNotifications('access-1', 'org-1')
    const read = await markNotificationRead('access-1', 'org-1', 'notice-1')

    expect(inbox.unread_count).toBe(1)
    expect(read.read_at).toBeTruthy()
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/v1/organizations/org-1/notifications/', expect.objectContaining({
      headers: expect.objectContaining({ Authorization: 'Bearer access-1' }),
    }))
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/v1/organizations/org-1/notifications/notice-1/read/', expect.objectContaining({ method: 'POST' }))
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
