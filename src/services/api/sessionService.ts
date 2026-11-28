import type { LanguageCode } from '../../types/preferences'
import type { ConsentRecord, Session } from '../../types/api'
import { clearCsrfToken, requestJson } from './apiClient'

export const sessionStorageKey = 'formai-session-id'

export function getStoredSessionId(): string | null {
  try {
    return window.localStorage.getItem(sessionStorageKey)
  } catch {
    throw new Error('Browser storage is unavailable; the saved session cannot be restored.')
  }
}

export function storeSessionId(sessionId: string | null) {
  try {
    if (sessionId) {
      window.localStorage.setItem(sessionStorageKey, sessionId)
    } else {
      window.localStorage.removeItem(sessionStorageKey)
    }
  } catch {
    throw new Error('Browser storage is unavailable; this session cannot be restored after refresh.')
  }
}

export async function createSession(language: LanguageCode): Promise<Session> {
  const created = await requestJson<Session & { csrf_token: string }>('/sessions', {
    method: 'POST',
    body: JSON.stringify({ selected_language: language }),
  })
  const session: Session = {
    id: created.id,
    created_at: created.created_at,
    updated_at: created.updated_at,
    selected_language: created.selected_language,
    consent_status: created.consent_status,
    session_status: created.session_status,
    current_stage: created.current_stage,
  }
  storeSessionId(session.id)
  return session
}

export function fetchSession(sessionId: string): Promise<Session> {
  return requestJson<Session>(`/sessions/${encodeURIComponent(sessionId)}`)
}

export function updateSessionLanguage(
  sessionId: string,
  language: LanguageCode,
): Promise<Session> {
  return requestJson<Session>(`/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'PATCH',
    body: JSON.stringify({ selected_language: language }),
  })
}

export function saveConsent(
  sessionId: string,
  consentGiven: boolean,
): Promise<ConsentRecord> {
  return requestJson<ConsentRecord>(
    `/sessions/${encodeURIComponent(sessionId)}/consent`,
    {
      method: 'POST',
      body: JSON.stringify({ consent_given: consentGiven }),
    },
  )
}

export function fetchConsent(sessionId: string): Promise<ConsentRecord> {
  return requestJson<ConsentRecord>(
    `/sessions/${encodeURIComponent(sessionId)}/consent`,
  )
}

export async function resetSession(sessionId: string): Promise<void> {
  await requestJson<{ reset: boolean }>(
    `/sessions/${encodeURIComponent(sessionId)}/reset`,
    { method: 'POST' },
  )
  storeSessionId(null)
  clearCsrfToken()
}
