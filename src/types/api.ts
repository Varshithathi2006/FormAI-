import type { LanguageCode } from './preferences'

export type ConsentStatus = 'pending' | 'granted' | 'withdrawn'

export type Session = {
  id: string
  created_at: string
  updated_at: string
  selected_language: LanguageCode
  consent_status: ConsentStatus
  session_status: 'active' | 'completed'
  current_stage: string
}

export type ConsentRecord = {
  id: string
  session_id: string
  consent_type: string
  consent_given: boolean
  timestamp: string
  consent_version: string
}

export type FormField = {
  id: string
  label: string
  type: string
  required: boolean
  question: string
  description: string
  sensitivity: string
  allowed_values: string[] | null
  validation: Record<string, unknown>
}

export type FieldStatus = {
  status: 'missing' | 'invalid' | 'unconfirmed' | 'completed'
  errors: string[]
}

export type ApplicationDraft = {
  id: string
  session_id: string
  form_type: string
  application_data: Record<string, string | null>
  confirmed_fields: string[]
  field_status: Record<string, FieldStatus>
  missing_fields: string[]
  validation_errors: Record<string, string[]>
  validation_status: string
  approval_status: string
  created_at: string
  updated_at: string
}

export type ConversationMessage = {
  id: string
  session_id: string
  role: 'user' | 'assistant'
  content: string
  language: LanguageCode
  created_at: string
}

export type ConversationResult = {
  assistant_message: string
  assistant_response: string
  application_data: Record<string, string | null>
  extracted_fields: {
    field_name: string
    value: string
    confidence: number
    evidence: string
    status: 'new' | 'updated' | 'needs_confirmation'
    needs_clarification: boolean
  }[]
  extracted_values: Record<string, unknown>
  field_confidence: Record<string, number>
  application: ApplicationDraft
  missing_fields: string[]
  validation_errors: Record<string, string[]>
  needs_confirmation: string[]
  needs_clarification: string[]
  removed_fields: string[]
  next_question: string | null
  conversation_stage: string
  completion_percentage: number
  required_fields_completed: string[]
  optional_fields_completed: string[]
}

export type ApiErrorBody = {
  code?: string
  message?: string
  fields?: string[]
  missing_fields?: string[]
  unconfirmed_fields?: string[]
  validation_errors?: Record<string, string[]>
  detail?: string | Record<string, unknown>
}
