const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/+$/, '')
let csrfToken: string | null = null
let csrfTokenRequest: Promise<string> | null = null

export class ApiError extends Error {
  readonly status: number
  readonly code: string | undefined
  readonly retryAfterSeconds: number | undefined

  constructor(
    message: string,
    status: number,
    code?: string,
    retryAfterSeconds?: number,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.retryAfterSeconds = retryAfterSeconds
  }
}

export function clearCsrfToken() {
  csrfToken = null
  csrfTokenRequest = null
}

async function getCsrfToken(): Promise<string> {
  if (csrfToken) {
    return csrfToken
  }
  if (!csrfTokenRequest) {
    csrfTokenRequest = fetch(`${API_BASE_URL}/csrf`, {
      credentials: 'include',
    })
      .then(async (response) => {
        const body: unknown = await response.json().catch(() => undefined)
        const token =
          typeof body === 'object' &&
          body !== null &&
          'csrf_token' in body &&
          typeof body.csrf_token === 'string'
            ? body.csrf_token
            : null
        if (!response.ok || !token) {
          const serviceUnavailable = response.status >= 500
          throw new ApiError(
            serviceUnavailable
              ? 'The FormAI service is temporarily unavailable. Please try again in a moment.'
              : 'Could not verify this browser session. Reload the page and try again.',
            response.status,
            serviceUnavailable
              ? 'csrf_service_unavailable'
              : 'csrf_token_unavailable',
          )
        }
        csrfToken = token
        return token
      })
      .catch((error: unknown) => {
        csrfTokenRequest = null
        if (error instanceof ApiError) {
          throw error
        }
        throw new ApiError(
          'Could not reach the FormAI service. Check your connection, then retry.',
          0,
          'backend_unreachable',
        )
      })
  }
  return csrfTokenRequest
}

function updateCsrfToken(body: unknown) {
  if (
    typeof body === 'object' &&
    body !== null &&
    'csrf_token' in body &&
    typeof body.csrf_token === 'string'
  ) {
    csrfToken = body.csrf_token
  }
}

function formatRetryDelay(seconds: number): string {
  if (seconds >= 3600) {
    const hours = Math.ceil(seconds / 3600)
    return `up to ${hours} ${hours === 1 ? 'hour' : 'hours'}`
  }
  if (seconds >= 60) {
    const minutes = Math.ceil(seconds / 60)
    return `up to ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}`
  }
  return `about ${seconds} ${seconds === 1 ? 'second' : 'seconds'}`
}

function getUserFacingError(
  status: number,
  code?: string,
  retryAfterSeconds?: number,
): string {
  switch (code) {
    case 'session_creation_rate_limited':
      return `Too many new applications were started from this connection. Please wait${retryAfterSeconds ? ` ${formatRetryDelay(retryAfterSeconds)}` : ''} before starting another.`
    case 'conversation_ip_rate_limited':
      return `Too many messages were sent from this connection. Please wait${retryAfterSeconds ? ` ${formatRetryDelay(retryAfterSeconds)}` : ''} before trying again.`
    case 'conversation_session_rate_limited':
      return `This conversation is moving too quickly. Please wait${retryAfterSeconds ? ` ${formatRetryDelay(retryAfterSeconds)}` : ''} before sending another message.`
    case 'session_turn_quota_exceeded':
      return 'This conversation has reached its message limit. Start a new application to continue.'
    case 'llm_usage_limit_reached':
      return `Conversation assistance is temporarily at capacity. Please try again${retryAfterSeconds ? ` in ${formatRetryDelay(retryAfterSeconds)}` : ' later'}.`
    case 'conversation_provider_unavailable':
    case 'llm_not_configured':
      return 'The conversation service is not ready yet. Your message was not submitted. Please try again later.'
    case 'llm_authentication_failed':
      return 'The conversation service could not connect. Your message was not submitted. Please try again later.'
    case 'llm_timeout':
      return 'The conversation service took too long to respond. Your message was not saved; please try again.'
    case 'language_not_supported':
      return 'The conversation service could not understand this language reliably. No message was saved; try simpler wording or contact your bank for help.'
    case 'application_not_ready':
      return 'Some required details still need attention before this draft can be approved.'
    case 'invalid_application_data':
      return 'One draft value is not in an accepted format. Review the highlighted field; other saved details are kept.'
    case 'unknown_fields':
      return 'The draft contains a field this version cannot process. Your saved information is kept; refresh the draft and retry.'
    case 'sensitive_information_not_allowed':
      return 'Remove identity-document numbers or banking credentials from the highlighted fields. Other saved details are kept.'
    case 'session_not_found':
      return 'This saved session is no longer available. Start a new application to continue.'
    case 'session_authentication_required':
      return 'This saved session could not be verified. Start a new application to continue.'
    default:
      if (status === 0) {
        return 'Could not reach the FormAI service. Check that the backend is running, then retry.'
      }
      if (status >= 500) {
        return 'FormAI could not complete that request. Check the conversation and draft before retrying.'
      }
      if (status === 404) {
        return 'The requested information could not be found. Start a new application or return to your draft.'
      }
      if (status === 409) {
        return 'This step is not available yet. Review the required details and try again.'
      }
      if (status === 429) {
        return `Too many requests. Please wait${retryAfterSeconds ? ` ${formatRetryDelay(retryAfterSeconds)}` : ''} before trying again.`
      }
      if (status === 422) {
        return 'Some information needs to be checked. Review the highlighted fields and try again.'
      }
      return 'FormAI could not complete that request. Please review your information and try again.'
  }
}

export async function requestJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  let response: Response
  const headers = new Headers(init.headers)
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (path !== '/health' && path !== '/csrf') {
    headers.set('X-CSRF-Token', await getCsrfToken())
  }
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      credentials: 'include',
      headers,
    })
  } catch {
    throw new ApiError(
      'Could not reach the FormAI service. Check that the backend is running, then retry.',
      0,
      'backend_unreachable',
    )
  }

  const body: unknown = await response.json().catch(() => undefined)
  if (!response.ok) {
    const detail =
      typeof body === 'object' && body !== null && 'detail' in body
        ? body.detail
        : undefined
    const code =
      typeof detail === 'object' && detail !== null && 'code' in detail
        ? String(detail.code)
        : undefined
    const retryAfterValue = Number(response.headers.get('Retry-After'))
    const retryAfterSeconds =
      Number.isSafeInteger(retryAfterValue) && retryAfterValue > 0
        ? retryAfterValue
        : undefined
    throw new ApiError(
      getUserFacingError(response.status, code, retryAfterSeconds),
      response.status,
      code,
      retryAfterSeconds,
    )
  }

  updateCsrfToken(body)
  return body as T
}

export async function requestBlob(path: string): Promise<Blob> {
  const token = await getCsrfToken()
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'X-CSRF-Token': token },
    })
  } catch {
    throw new ApiError(
      'Could not reach the FormAI service. Check that the backend is running, then retry.',
      0,
      'backend_unreachable',
    )
  }

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => undefined)
    const detail =
      typeof body === 'object' && body !== null && 'detail' in body
        ? body.detail
        : undefined
    const code =
      typeof detail === 'object' && detail !== null && 'code' in detail
        ? String(detail.code)
        : undefined
    throw new ApiError(getUserFacingError(response.status, code), response.status, code)
  }
  return response.blob()
}
