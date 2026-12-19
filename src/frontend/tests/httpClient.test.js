import { request, ApiError } from '../services/httpClient.js'

const originalFetch = globalThis.fetch

afterEach(() => {
  globalThis.fetch = originalFetch
  jest.useRealTimers()
})

function installFetch(behavior) {
  const fn = jest.fn((_url, init) => behavior(_url, init))
  globalThis.fetch = fn
  return fn
}

function mockResolved(value, status = 200) {
  const text = value === null || value === undefined ? '' : JSON.stringify(value)
  const response = { ok: status >= 200 && status < 300, status, text: () => Promise.resolve(text) }
  return installFetch(() => Promise.resolve(response))
}

function mockRejected(error) {
  return installFetch(() => Promise.reject(error))
}

function abortableFetch() {
  return installFetch((_url, init) => {
    return new Promise((resolve, reject) => {
      const onAbort = () => {
        const err = new Error('The operation was aborted.')
        err.name = 'AbortError'
        reject(err)
      }
      if (init?.signal?.aborted) {
        onAbort()
        return
      }
      init?.signal?.addEventListener('abort', onAbort)
    })
  })
}

describe('httpClient request', () => {
  test('sends a JSON request with the bearer token and returns the payload', async () => {
    const fetch = mockResolved({ ok: true }, 200)
    const payload = await request('/api/test', {
      method: 'POST',
      body: { a: 1 },
      token: 'token-123',
    })

    expect(payload).toEqual({ ok: true })
    const [url, init] = fetch.mock.calls[0]
    expect(url).toContain('/api/test')
    expect(init.method).toBe('POST')
    expect(init.headers.Authorization).toBe('Bearer token-123')
    expect(typeof init.signal).toBe('object')
  })

  test('converts a non-ok JSON error response into an ApiError', async () => {
    mockResolved(
      { error: { message: 'Boom', code: 'validation_error', fields: { name: 'x' } } },
      400,
    )

    await expect(request('/api/test')).rejects.toMatchObject(
      new ApiError('Boom', 400, 'validation_error', { name: 'x' }),
    )
  })

  test('reports a network error when the server cannot be reached', async () => {
    mockRejected(new Error('connection refused'))

    await expect(request('/api/test')).rejects.toMatchObject(
      new ApiError(
        'Cannot reach the SplitNest server. Check that the backend is running.',
        0,
        'network_error',
      ),
    )
  })

  test('reports a timeout when the request does not settle in time', async () => {
    abortableFetch()
    const promise = request('/api/test', { timeoutMs: 20 })

    await expect(promise).rejects.toMatchObject(
      new ApiError(
        'The request took too long to complete. Please try again.',
        0,
        'request_timeout',
      ),
    )
  })

  test('returns null payload for a 204 response', async () => {
    mockResolved(null, 204)
    const payload = await request('/api/test', { method: 'DELETE' })
    expect(payload).toBeNull()
  })
})
