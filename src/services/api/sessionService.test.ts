import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  createSession,
  resetSession,
  saveConsent,
  sessionStorageKey,
} from './sessionService'
import { clearCsrfToken } from './apiClient'

describe('sessionService', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    window.localStorage.clear()
    clearCsrfToken()
  })

  it('creates a backend session and persists only its id for refresh recovery', async () => {
    const session = {
      id: 'session-123',
      selected_language: 'en',
      consent_status: 'pending',
      session_status: 'active',
      current_stage: 'CONSENT_PENDING',
      created_at: '2026-11-28T00:00:00Z',
      updated_at: '2026-11-28T00:00:00Z',
    }
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrf_token: 'csrf-test-token' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ ...session, csrf_token: 'csrf-test-token' }), {
          status: 201,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
    vi.stubGlobal('fetch', fetchMock)

    await expect(createSession('en')).resolves.toEqual(session)

    const createOptions = fetchMock.mock.calls[1]?.[1] as RequestInit
    expect(fetchMock.mock.calls[1]?.[0]).toBe('/api/sessions')
    expect(createOptions.method).toBe('POST')
    expect(createOptions.credentials).toBe('include')
    expect(new Headers(createOptions.headers).get('X-CSRF-Token')).toBe(
      'csrf-test-token',
    )
    expect(createOptions.body).toBe(JSON.stringify({ selected_language: 'en' }))
    expect(window.localStorage.getItem(sessionStorageKey)).toBe('session-123')
  })

  it('records consent through the backend endpoint', async () => {
    const consent = {
      id: 'consent-123',
      session_id: 'session-123',
      consent_type: 'application_processing',
      consent_given: true,
      timestamp: '2026-11-28T00:00:00Z',
      consent_version: 'v1',
    }
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrf_token: 'csrf-test-token' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(consent), {
          status: 201,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
    vi.stubGlobal('fetch', fetchMock)

    await expect(saveConsent('session-123', true)).resolves.toEqual(consent)
    expect(fetchMock.mock.calls[1]?.[0]).toBe(
      '/api/sessions/session-123/consent',
    )
    const consentOptions = fetchMock.mock.calls[1]?.[1] as RequestInit
    expect(consentOptions.method).toBe('POST')
    expect(new Headers(consentOptions.headers).get('X-CSRF-Token')).toBe(
      'csrf-test-token',
    )
  })

  it('clears the stored session only after backend reset succeeds', async () => {
    window.localStorage.setItem(sessionStorageKey, 'session-123')
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ csrf_token: 'csrf-test-token' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ reset: true }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        ),
    )

    await resetSession('session-123')

    expect(window.localStorage.getItem(sessionStorageKey)).toBeNull()
  })

  it('retains the saved session when backend reset fails', async () => {
    window.localStorage.setItem(sessionStorageKey, 'session-123')
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ csrf_token: 'csrf-test-token' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        )
        .mockResolvedValueOnce(
          new Response('{}', {
            status: 500,
            headers: { 'Content-Type': 'application/json' },
          }),
        ),
    )

    await expect(resetSession('session-123')).rejects.toThrow()
    expect(window.localStorage.getItem(sessionStorageKey)).toBe('session-123')
  })
})
