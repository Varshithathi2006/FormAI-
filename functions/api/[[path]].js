const GATEWAY_HEADER = 'x-formai-gateway-secret'
const CLIENT_IP_HEADER = 'x-formai-client-ip'

function configurationError() {
  return Response.json(
    {
      detail: {
        code: 'api_gateway_unavailable',
        message: 'The FormAI service is not configured yet.',
      },
    },
    { status: 503, headers: { 'cache-control': 'no-store' } },
  )
}

function requestTooLarge() {
  return Response.json(
    {
      detail: {
        code: 'request_body_too_large',
        message: 'This request is too large. Please shorten your message and try again.',
      },
    },
    { status: 413, headers: { 'cache-control': 'no-store' } },
  )
}

function requestInvalid() {
  return Response.json(
    {
      detail: {
        code: 'invalid_request',
        message: 'This request could not be read.',
      },
    },
    { status: 400, headers: { 'cache-control': 'no-store' } },
  )
}

async function readBodyWithinLimit(request, maximumBytes) {
  const declaredLength = request.headers.get('content-length')
  if (declaredLength !== null) {
    if (!/^\d+$/.test(declaredLength)) {
      return { error: 'invalid' }
    }
    if (Number(declaredLength) > maximumBytes) {
      return { error: 'too_large' }
    }
  }

  if (!request.body) {
    return { body: undefined }
  }

  const reader = request.body.getReader()
  const chunks = []
  let totalBytes = 0
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) {
        break
      }
      totalBytes += value.byteLength
      if (totalBytes > maximumBytes) {
        await reader.cancel()
        return { error: 'too_large' }
      }
      chunks.push(value)
    }
  } catch {
    return { error: 'invalid' }
  }

  const body = new Uint8Array(totalBytes)
  let offset = 0
  for (const chunk of chunks) {
    body.set(chunk, offset)
    offset += chunk.byteLength
  }
  return { body }
}

function getBackendOrigin(value) {
  if (!value) {
    return null
  }
  try {
    const url = new URL(value)
    const localHttp =
      url.protocol === 'http:' &&
      (url.hostname === 'localhost' ||
        url.hostname === '127.0.0.1' ||
        url.hostname === '[::1]')
    if (
      (url.protocol !== 'https:' && !localHttp) ||
      url.username ||
      url.password ||
      url.pathname !== '/' ||
      url.search ||
      url.hash
    ) {
      return null
    }
    return url.origin
  } catch {
    return null
  }
}

export async function onRequest({ request, env }) {
  const backendOrigin = getBackendOrigin(env.FORM_AI_BACKEND_URL)
  const gatewaySecret = env.FORM_AI_GATEWAY_SECRET
  if (!backendOrigin || typeof gatewaySecret !== 'string' || gatewaySecret.length < 32) {
    return configurationError()
  }

  const incomingUrl = new URL(request.url)
  if (incomingUrl.pathname !== '/api' && !incomingUrl.pathname.startsWith('/api/')) {
    return new Response('Not found', { status: 404 })
  }

  const bodyResult = await readBodyWithinLimit(request, 65536)
  if (bodyResult.error === 'too_large') {
    return requestTooLarge()
  }
  if (bodyResult.error) {
    return requestInvalid()
  }

  const headers = new Headers(request.headers)
  headers.delete(GATEWAY_HEADER)
  headers.delete(CLIENT_IP_HEADER)
  headers.delete('host')
  headers.delete('content-length')
  headers.delete('x-forwarded-for')
  headers.delete('x-real-ip')
  headers.delete('cf-connecting-ip')
  headers.delete('forwarded')
  const cloudflareClientIp = request.headers.get('cf-connecting-ip')
  if (cloudflareClientIp) {
    headers.set(CLIENT_IP_HEADER, cloudflareClientIp)
  }
  headers.set(GATEWAY_HEADER, gatewaySecret)

  const upstreamUrl = new URL(
    `${incomingUrl.pathname}${incomingUrl.search}`,
    backendOrigin,
  )
  let upstreamResponse
  try {
    const method = request.method.toUpperCase()
    upstreamResponse = await fetch(upstreamUrl, {
      method,
      headers,
      body: method === 'GET' || method === 'HEAD' ? undefined : bodyResult.body,
      redirect: 'manual',
    })
  } catch {
    return Response.json(
      {
        detail: {
          code: 'backend_unavailable',
          message: 'The FormAI service is temporarily unavailable. Please try again later.',
        },
      },
      { status: 502, headers: { 'cache-control': 'no-store' } },
    )
  }

  const responseHeaders = new Headers(upstreamResponse.headers)
  responseHeaders.set('cache-control', 'no-store')
  return new Response(upstreamResponse.body, {
    status: upstreamResponse.status,
    statusText: upstreamResponse.statusText,
    headers: responseHeaders,
  })
}
