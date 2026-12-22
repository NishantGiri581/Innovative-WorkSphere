const API_ROOT = import.meta.env.VITE_API_BASE_URL || '/api/v1'
const SESSION_KEY = 'worksphere.session'
const COOKIE_SESSION = 'cookie-session'
let sessionMemory = null
let csrfToken = null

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
  const response = await fetch(`${API_ROOT}/auth/csrf/`, {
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
  const cookieAuth = token === COOKIE_SESSION
  const needsCsrf = unsafe && (!token || cookieAuth)
  if (needsCsrf && !csrfToken) await ensureCsrfToken()
  const headers = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token && !cookieAuth) headers.Authorization = `Bearer ${token}`
  if (needsCsrf && csrfToken) headers['X-CSRFToken'] = csrfToken
  let response
  try {
    response = await fetch(path.startsWith('http') ? path : `${API_ROOT}${path}`, {
      method,
      headers,
      credentials: 'include',
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    })
  } catch {
    throw new Error('Could not reach WorkSphere. Check that the API is running and try again.')
  }
  if (response.status === 401 && token === COOKIE_SESSION && retry) {
    try {
      const refreshed = await fetch(`${API_ROOT}/auth/token/refresh/`, {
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

export function listTasks(token, organizationId) {
  return allResults(`/organizations/${organizationId}/tasks/`, token)
}

export function listMemberships(token, organizationId) {
  return allResults(`/organizations/${organizationId}/memberships/`, token)
}

export function getAnalyticsSummary(token, organizationId, periodDays = 30) {
  return request(`/organizations/${organizationId}/analytics/summary/?period_days=${periodDays}`, { token })
}

export function listNotifications(token, organizationId) {
  return request(`/organizations/${organizationId}/notifications/`, { token })
}

export function markNotificationRead(token, organizationId, notificationId) {
  return request(`/organizations/${organizationId}/notifications/${notificationId}/read/`, { token, method: 'POST', body: {} })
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

export async function loadWorkspace(token, organizationId) {
  const [employees, tasks, memberships] = await Promise.all([
    listEmployees(token, organizationId),
    listTasks(token, organizationId),
    listMemberships(token, organizationId),
  ])
  return { employees: results(employees), tasks: results(tasks), memberships: results(memberships) }
}

export function createEmployee(token, organizationId, values) {
  return request(`/organizations/${organizationId}/employees/`, { token, method: 'POST', body: values })
}

export function createTask(token, organizationId, values) {
  return request(`/organizations/${organizationId}/tasks/`, { token, method: 'POST', body: values })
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
