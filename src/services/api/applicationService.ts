import type { ApplicationDraft, FormField } from '../../types/api'
import { requestJson } from './apiClient'

function applicationPath(sessionId: string) {
  return `/sessions/${encodeURIComponent(sessionId)}/application`
}

export function fetchFormSchema(sessionId: string): Promise<FormField[]> {
  return requestJson<FormField[]>(`${applicationPath(sessionId)}/schema`)
}

export function fetchApplication(sessionId: string): Promise<ApplicationDraft> {
  return requestJson<ApplicationDraft>(applicationPath(sessionId))
}

export function updateApplication(
  sessionId: string,
  data: Record<string, unknown>,
  confirmedFields?: string[],
): Promise<ApplicationDraft> {
  return requestJson<ApplicationDraft>(applicationPath(sessionId), {
    method: 'PATCH',
    body: JSON.stringify({
      data,
      ...(confirmedFields ? { confirmed_fields: confirmedFields } : {}),
    }),
  })
}

export function validateApplication(sessionId: string) {
  return requestJson<{
    valid: boolean
    missing_fields: string[]
    validation_errors: Record<string, string[]>
  }>(`${applicationPath(sessionId)}/validate`, { method: 'POST' })
}

export function approveApplication(sessionId: string): Promise<ApplicationDraft> {
  return requestJson<ApplicationDraft>(`${applicationPath(sessionId)}/approve`, {
    method: 'POST',
    body: JSON.stringify({ confirmation: true }),
  })
}
