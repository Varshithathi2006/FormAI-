import type { ConversationMessage, ConversationResult } from '../../types/api'
import { requestJson } from './apiClient'

export function fetchMessages(
  sessionId: string,
): Promise<{ messages: ConversationMessage[] }> {
  return requestJson(`/sessions/${encodeURIComponent(sessionId)}/messages`)
}

export function sendMessage(
  sessionId: string,
  content: string,
): Promise<ConversationResult> {
  return requestJson(`/sessions/${encodeURIComponent(sessionId)}/messages`, {
    method: 'POST',
    body: JSON.stringify({ content }),
  })
}
