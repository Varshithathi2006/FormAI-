import { requestBlob } from './apiClient'

export function downloadApplicationPdf(sessionId: string): Promise<Blob> {
  return requestBlob(
    `/sessions/${encodeURIComponent(sessionId)}/documents/pdf`,
  )
}
