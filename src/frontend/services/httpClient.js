const TOKEN_KEY = 'splitnest.token'

// API base URL. Injected by Vite at build time via `define` (__API_BASE_URL__,
// derived from VITE_API_BASE_URL). Falls back to same-origin /api for
// development and for test runners that do not define it.
const API_BASE_URL = (() => {
  let base = '/api'
  try {
    // eslint-disable-next-line no-undef
    const configured = typeof __API_BASE_URL__ !== 'undefined' ? __API_BASE_URL__ : null
    if (configured) {
      base = configured.replace(/\/$/, '')
    }
  } catch {
    // Keep the /api fallback.
  }
  // Prevent duplicated /api/api paths when the base URL already carries the
  // /api prefix. The bare '/api' fallback (same-origin) is left untouched.
  if (base !== '/api' && base.endsWith('/api')) {
    base = base.slice(0, -4)
  }
  return base
})()
// Default request timeout: production networks are less predictable than
// localhost. A request that never settles leaves the UI stuck in a loading state.
const DEFAULT_TIMEOUT_MS = 30000

console.log(API_BASE_URL)

export class ApiError extends Error {
  constructor(message, status = 0, code = 'request_failed', fields = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

function read(storage, key) {
  try {
    return storage.getItem(key)
  } catch {
    return null
  }
}

function write(storage, key, value) {
  try {
    storage.setItem(key, value)
  } catch {
    // Storage can be unavailable in private browsing.
  }
}

function remove(storage, key) {
  try {
    storage.removeItem(key)
  } catch {
    // Nothing else to do.
  }
}

export function getStoredToken() {
  return (
    read(globalThis.localStorage, TOKEN_KEY) ||
    read(globalThis.sessionStorage, TOKEN_KEY)
  )
}

export function setStoredToken(token, persist = true) {
  clearStoredToken()
  write(persist ? globalThis.localStorage : globalThis.sessionStorage, TOKEN_KEY, token)
}

export function clearStoredToken() {
  remove(globalThis.localStorage, TOKEN_KEY)
  remove(globalThis.sessionStorage, TOKEN_KEY)
}

function timeoutSignal(ms) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), ms)
  // Allow callers to clear the timer when the request settles early.
  controller._clearTimer = () => clearTimeout(timer)
  return controller
}

export async function request(path, { method = 'GET', body, token, auth = true, timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
  const headers = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  const sessionToken = token ?? (auth ? getStoredToken() : null)
  if (sessionToken) headers.Authorization = `Bearer ${sessionToken}`

  const controller = timeoutSignal(timeoutMs > 0 ? timeoutMs : DEFAULT_TIMEOUT_MS)

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      signal: controller.signal,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    controller._clearTimer()
    if (error.name === 'AbortError') {
      throw new ApiError(
        'The request took too long to complete. Please try again.',
        0,
        'request_timeout',
      )
    }
    throw new ApiError(
      'Cannot reach the SplitNest server. Check that the backend is running.',
      0,
      'network_error',
    )
  }

  controller._clearTimer()

  const text = response.status === 204 ? '' : await response.text()
  let payload = null
  if (text) {
    try {
      payload = JSON.parse(text)
    } catch {
      payload = null
    }
  }

  if (!response.ok) {
    const error = payload?.error ?? {}
    throw new ApiError(
      error.message || `The request failed (HTTP ${response.status}).`,
      response.status,
      error.code || 'request_failed',
      error.fields || {},
    )
  }

  return payload
}
