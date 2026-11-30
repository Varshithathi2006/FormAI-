import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, clearCsrfToken, requestJson } from './apiClient'

describe('requestJson', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    clearCsrfToken()
  })

  it('returns parsed JSON on successful responses', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ status: 'ok' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )

    await expect(requestJson<{ status: string }>('/health')).resolves.toEqual({
      status: 'ok',
    })
  })

  it('maps provider failures to safe user-facing errors', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrf_token: 'csrf-test-token' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            detail: {
              code: 'conversation_provider_unavailable',
              message: 'Untrusted backend detail must not be shown.',
            },
          }),
          { status: 503, headers: { 'Content-Type': 'application/json' } },
        ),
      )
    vi.stubGlobal(
      'fetch',
      fetchMock,
    )

    await expect(requestJson('/sessions/id/messages', { method: 'POST' })).rejects.toMatchObject({
      name: 'ApiError',
      status: 503,
      code: 'conversation_provider_unavailable',
      message: 'The conversation service is not ready yet. Your message was not submitted. Please try again later.',
    })
    const requestOptions = fetchMock.mock.calls[1]?.[1] as RequestInit
    expect(fetchMock.mock.calls[1]?.[0]).toBe('/api/sessions/id/messages')
    expect(requestOptions.credentials).toBe('include')
    expect(new Headers(requestOptions.headers).get('X-CSRF-Token')).toBe(
      'csrf-test-token',
    )
  })

  it('explains session creation rate limits using the safe Retry-After header', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrf_token: 'csrf-test-token' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            detail: {
              code: 'session_creation_rate_limited',
              message: 'Internal details must not be shown.',
            },
          }),
          {
            status: 429,
            headers: {
              'Content-Type': 'application/json',
              'Retry-After': '3600',
            },
          },
        ),
      )
    vi.stubGlobal('fetch', fetchMock)

    await expect(
      requestJson('/sessions', {
        method: 'POST',
        body: JSON.stringify({ selected_language: 'en' }),
      }),
    ).rejects.toMatchObject({
      name: 'ApiError',
      status: 429,
      code: 'session_creation_rate_limited',
      retryAfterSeconds: 3600,
      message:
        'Too many new applications were started from this connection. Please wait up to 1 hour before starting another.',
    })
  })

  it('bootstraps a CSRF token before creating a session with credentials enabled', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrf_token: 'csrf-test-token' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: 'session-1', csrf_token: 'csrf-test-token' }), {
          status: 201,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
    vi.stubGlobal('fetch', fetchMock)

    await requestJson('/sessions', {
      method: 'POST',
      body: JSON.stringify({ selected_language: 'en' }),
    })

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      '/api/csrf',
      expect.objectContaining({ credentials: 'include' }),
    )
    const requestOptions = fetchMock.mock.calls[1]?.[1] as RequestInit
    expect(fetchMock.mock.calls[1]?.[0]).toBe('/api/sessions')
    expect(requestOptions.credentials).toBe('include')
    expect(new Headers(requestOptions.headers).get('X-CSRF-Token')).toBe(
      'csrf-test-token',
    )
  })

  it('reports a CSRF bootstrap server failure as a service outage', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response('Bad Gateway', {
          status: 502,
          headers: { 'Content-Type': 'text/plain' },
        }),
      ),
    )

    await expect(
      requestJson('/sessions', {
        method: 'POST',
        body: JSON.stringify({ selected_language: 'en' }),
      }),
    ).rejects.toMatchObject({
      name: 'ApiError',
      status: 502,
      code: 'csrf_service_unavailable',
      message:
        'The FormAI service is temporarily unavailable. Please try again in a moment.',
    })
  })

  it('keeps CSRF verification messaging for a successful response without a token', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ status: 'ok' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )

    await expect(requestJson('/sessions')).rejects.toMatchObject({
      name: 'ApiError',
      status: 200,
      code: 'csrf_token_unavailable',
      message: 'Could not verify this browser session. Reload the page and try again.',
    })
  })

  it('explains backend connection failures', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))

    await expect(requestJson('/health')).rejects.toBeInstanceOf(ApiError)
    await expect(requestJson('/health')).rejects.toMatchObject({
      status: 0,
      code: 'backend_unreachable',
    })
  })
})
