import { afterEach, describe, expect, it, vi } from 'vitest'
import { ReadableStream } from 'node:stream/web'
import { onRequest } from './[[path]].js'

const gatewaySecret = 'test-gateway-secret-with-at-least-32-characters'
const env = {
  FORM_AI_BACKEND_URL: 'https://formai-backend.example',
  FORM_AI_GATEWAY_SECRET: gatewaySecret,
}

function context(path, init = {}, overrides = env) {
  return {
    request: new Request(`https://formai.pages.dev${path}`, init),
    env: overrides,
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Pages API gateway', () => {
  it('overwrites client gateway secrets and forwards the same-origin API request', async () => {
    const fetchMock = vi.fn(async () => new Response('created', { status: 201 }))
    vi.stubGlobal('fetch', fetchMock)

    const response = await onRequest(
      context(
        '/api/sessions?source=welcome',
        {
          method: 'POST',
          headers: {
            'content-type': 'application/json',
            cookie: 'formai_csrf=test-cookie',
            'x-csrf-token': 'test-token',
            'x-formai-gateway-secret': 'client-controlled-value',
            'x-formai-client-ip': '198.51.100.55',
            'cf-connecting-ip': '203.0.113.99',
            'x-forwarded-for': '203.0.113.99',
          },
          body: '{"selected_language":"en"}',
        },
      ),
    )

    expect(response.status).toBe(201)
    expect(await response.text()).toBe('created')
    const [forwardedUrl, forwardedInit] = fetchMock.mock.calls[0]
    expect(forwardedUrl.toString()).toBe(
      'https://formai-backend.example/api/sessions?source=welcome',
    )
    const forwardedHeaders = new Headers(forwardedInit.headers)
    expect(forwardedHeaders.get('x-formai-gateway-secret')).toBe(gatewaySecret)
    expect(forwardedHeaders.get('cookie')).toBe('formai_csrf=test-cookie')
    expect(forwardedHeaders.get('x-csrf-token')).toBe('test-token')
    expect(forwardedHeaders.get('x-formai-client-ip')).toBe('203.0.113.99')
    expect(forwardedHeaders.has('x-forwarded-for')).toBe(false)
    expect(forwardedHeaders.has('cf-connecting-ip')).toBe(false)
    expect(forwardedHeaders.has('content-length')).toBe(false)
    expect(await new Response(forwardedInit.body).text()).toBe('{"selected_language":"en"}')
    expect(response.headers.get('cache-control')).toBe('no-store')
  })

  it('fails closed without configuration and never calls the backend', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)

    const response = await onRequest(
      context('/api/health', {}, { FORM_AI_BACKEND_URL: env.FORM_AI_BACKEND_URL }),
    )

    expect(response.status).toBe(503)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('rejects non-HTTPS production backend URLs', async () => {
    const response = await onRequest(
      context('/api/health', {}, {
        ...env,
        FORM_AI_BACKEND_URL: 'http://backend.example',
      }),
    )

    expect(response.status).toBe(503)
  })

  it('rejects oversized declared bodies before contacting the backend', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)

    const response = await onRequest(
      context(
        '/api/sessions',
        {
          method: 'POST',
          headers: { 'content-length': '65537' },
          body: 'x',
        },
      ),
    )

    expect(response.status).toBe(413)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('rejects oversized streamed bodies without a Content-Length header', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    const body = new ReadableStream({
      start(controller) {
        controller.enqueue(new Uint8Array(32768))
        controller.enqueue(new Uint8Array(32769))
        controller.close()
      },
    })

    const response = await onRequest(
      context('/api/conversations', { method: 'POST', body, duplex: 'half' }),
    )

    expect(response.status).toBe(413)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('returns a safe gateway error when the backend cannot be reached', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('private upstream detail')))

    const response = await onRequest(context('/api/health'))
    const body = await response.text()

    expect(response.status).toBe(502)
    expect(body).not.toContain('private upstream detail')
    expect(body).not.toContain(gatewaySecret)
  })
})
