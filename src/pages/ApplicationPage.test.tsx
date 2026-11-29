import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { ApplicationDraft, ConversationMessage, FormField } from '../types/api'
import { ApiError } from '../services/api/apiClient'
import ApplicationPage from './ApplicationPage'

const mocks = vi.hoisted(() => ({
  useSession: vi.fn(),
  useExperience: vi.fn(),
  navigate: vi.fn(),
  fetchApplication: vi.fn(),
  fetchFormSchema: vi.fn(),
  updateApplication: vi.fn(),
  fetchMessages: vi.fn(),
  sendMessage: vi.fn(),
  reset: vi.fn(),
  withdrawConsent: vi.fn(),
  useSpeechRecognition: vi.fn(),
  speechStart: vi.fn(),
  speechStop: vi.fn(),
  speechCancel: vi.fn(),
  speechReset: vi.fn(),
}))

vi.mock('../context/SessionContext', () => ({
  useSession: mocks.useSession,
}))

vi.mock('../context/ExperienceContext', () => ({
  useExperience: mocks.useExperience,
}))

vi.mock('../hooks/useSpeechRecognition', () => ({
  useSpeechRecognition: mocks.useSpeechRecognition,
}))

vi.mock('react-router-dom', () => ({
  Link: () => null,
  Navigate: () => null,
  useNavigate: () => mocks.navigate,
}))

vi.mock('../services/api/applicationService', () => ({
  fetchApplication: mocks.fetchApplication,
  fetchFormSchema: mocks.fetchFormSchema,
  updateApplication: mocks.updateApplication,
}))

vi.mock('../services/api/conversationService', () => ({
  fetchMessages: mocks.fetchMessages,
  sendMessage: mocks.sendMessage,
}))

const session = {
  id: 'session-123',
  selected_language: 'en' as const,
  consent_status: 'granted' as const,
  session_status: 'active' as const,
  current_stage: 'APPLICATION_IN_PROGRESS',
  created_at: '2026-11-28T00:00:00Z',
  updated_at: '2026-11-28T00:00:00Z',
}

const schema: FormField[] = [
  {
    id: 'full_name',
    label: 'Full name',
    type: 'text',
    required: true,
    question: 'What is your full name?',
    description: 'Name for the draft.',
    sensitivity: 'personal',
    allowed_values: null,
    validation: {},
  },
  {
    id: 'occupation',
    label: 'Occupation',
    type: 'text',
    required: true,
    question: 'What work do you do?',
    description: 'A short description of your work.',
    sensitivity: 'personal',
    allowed_values: null,
    validation: {},
  },
]

function makeDraft(
  applicationData: Record<string, string | null> = {
    full_name: 'Asha Rao',
    occupation: null,
  },
  confirmedFields: string[] = [],
): ApplicationDraft {
  const missingFields = Object.entries(applicationData)
    .filter(([, value]) => value === null || value === '')
    .map(([fieldId]) => fieldId)
  return {
    id: 'draft-123',
    session_id: session.id,
    form_type: 'savings_account',
    application_data: applicationData,
    confirmed_fields: confirmedFields,
    field_status: {
      full_name: {
        status: applicationData.full_name ? (confirmedFields.includes('full_name') ? 'completed' : 'unconfirmed') : 'missing',
        errors: [],
      },
      occupation: {
        status: applicationData.occupation ? (confirmedFields.includes('occupation') ? 'completed' : 'unconfirmed') : 'missing',
        errors: [],
      },
    },
    missing_fields: missingFields,
    validation_errors: {},
    validation_status: missingFields.length ? 'incomplete' : 'valid',
    approval_status: 'not_approved',
    created_at: '2026-11-28T00:00:00Z',
    updated_at: '2026-11-28T00:00:00Z',
  }
}

function renderApplication() {
  return render(<ApplicationPage />)
}

describe('ApplicationPage', () => {
  let currentDraft: ApplicationDraft

  beforeEach(() => {
    currentDraft = makeDraft()
    mocks.useSession.mockReturnValue({
      session,
      isRestoring: false,
      error: null,
      reset: mocks.reset,
      withdrawConsent: mocks.withdrawConsent,
    })
    mocks.useExperience.mockReturnValue({ language: 'en' })
    mocks.useSpeechRecognition.mockReturnValue({
      state: { status: 'idle' },
      transcript: '',
      isSupported: true,
      start: mocks.speechStart,
      stop: mocks.speechStop,
      cancel: mocks.speechCancel,
      reset: mocks.speechReset,
    })
    mocks.navigate.mockReset()
    mocks.fetchFormSchema.mockResolvedValue(schema)
    mocks.fetchApplication.mockImplementation(async () => currentDraft)
    mocks.fetchMessages.mockResolvedValue({ messages: [] })
    mocks.updateApplication.mockImplementation(
      async (_sessionId: string, data: Record<string, string | null>, confirmed?: string[]) => {
        currentDraft = makeDraft(
          { ...currentDraft.application_data, ...data },
          confirmed ?? currentDraft.confirmed_fields,
        )
        return currentDraft
      },
    )
    mocks.sendMessage.mockResolvedValue({
      assistant_message: 'I recorded your occupation.',
      assistant_response: 'I recorded your occupation.',
      application_data: { full_name: 'Asha Rao', occupation: 'Teacher' },
      extracted_fields: [],
      extracted_values: { occupation: 'Teacher' },
      field_confidence: { occupation: 0.96 },
      application: makeDraft(
        { full_name: 'Asha Rao', occupation: 'Teacher' },
        ['full_name'],
      ),
      missing_fields: [],
      validation_errors: {},
      needs_confirmation: [],
      needs_clarification: [],
      removed_fields: [],
      next_question: null,
      conversation_stage: 'CLARIFICATION_REQUIRED',
      completion_percentage: 100,
      required_fields_completed: ['full_name', 'occupation'],
      optional_fields_completed: [],
    })
    mocks.reset.mockResolvedValue(undefined)
    mocks.withdrawConsent.mockResolvedValue(undefined)
    vi.clearAllMocks()
  })

  it('sends through the backend and reflects the returned fields and conversation history', async () => {
    const userMessage: ConversationMessage = {
      id: 'message-user',
      session_id: session.id,
      role: 'user',
      content: 'I am a teacher.',
      language: 'en',
      created_at: '2026-11-28T00:00:00Z',
    }
    const assistantMessage: ConversationMessage = {
      ...userMessage,
      id: 'message-assistant',
      role: 'assistant',
      content: 'I recorded your occupation.',
    }
    mocks.fetchMessages
      .mockResolvedValueOnce({ messages: [] })
      .mockResolvedValueOnce({ messages: [userMessage, assistantMessage] })

    renderApplication()
    const messageBox = await screen.findByLabelText('Your message')
    fireEvent.change(messageBox, { target: { value: 'I am a teacher.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    await waitFor(() => {
      expect(mocks.sendMessage).toHaveBeenCalledWith(session.id, 'I am a teacher.')
    })
    expect(await screen.findByText('I recorded your occupation.')).toBeInTheDocument()
    expect(
      document.querySelector<HTMLInputElement>('#application-occupation'),
    ).toHaveValue('Teacher')
  })

  it('lets the user review and edit a recognized transcript before sending it through the existing API', async () => {
    mocks.useSpeechRecognition.mockReturnValue({
      state: { status: 'transcript' },
      transcript: 'I live in Coimbatore.',
      isSupported: true,
      start: mocks.speechStart,
      stop: mocks.speechStop,
      cancel: mocks.speechCancel,
      reset: mocks.speechReset,
    })
    renderApplication()

    const messageBox = await screen.findByLabelText('Your message')
    await waitFor(() => expect(messageBox).toHaveValue('I live in Coimbatore.'))
    expect(screen.getByRole('status')).toHaveTextContent(
      'Transcript ready. Review or edit it before sending.',
    )
    fireEvent.change(messageBox, {
      target: { value: 'I live near Coimbatore.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    await waitFor(() => {
      expect(mocks.sendMessage).toHaveBeenCalledWith(
        session.id,
        'I live near Coimbatore.',
      )
    })
    expect(mocks.speechReset).toHaveBeenCalledOnce()
  })

  it('sends a complete voice transcript and populates fields from the returned draft', async () => {
    const transcript =
      'My full name is Demo User and my mobile number is 9360 445442, occupation is engineering.'
    mocks.useSpeechRecognition.mockReturnValue({
      state: { status: 'transcript' },
      transcript,
      isSupported: true,
      start: mocks.speechStart,
      stop: mocks.speechStop,
      cancel: mocks.speechCancel,
      reset: mocks.speechReset,
    })
    mocks.sendMessage.mockResolvedValueOnce({
      assistant_message: 'I noted your details.',
      assistant_response: 'I noted your details.',
      application_data: { full_name: 'Demo User', occupation: 'engineering' },
      extracted_fields: [
        {
          field_name: 'full_name',
          value: 'Demo User',
          confidence: 0.96,
          evidence: 'My full name is Demo User',
          status: 'new',
          needs_clarification: false,
        },
        {
          field_name: 'occupation',
          value: 'engineering',
          confidence: 0.96,
          evidence: 'occupation is engineering',
          status: 'new',
          needs_clarification: false,
        },
      ],
      extracted_values: { full_name: 'Demo User', occupation: 'engineering' },
      field_confidence: { full_name: 0.96, occupation: 0.96 },
      application: makeDraft(
        { full_name: 'Demo User', occupation: 'engineering' },
        ['full_name', 'occupation'],
      ),
      missing_fields: [],
      validation_errors: {},
      needs_confirmation: [],
      needs_clarification: [],
      removed_fields: [],
      next_question: null,
      conversation_stage: 'REVIEW_REQUIRED',
      completion_percentage: 100,
      required_fields_completed: ['full_name', 'occupation'],
      optional_fields_completed: [],
    })
    renderApplication()

    const messageBox = await screen.findByLabelText('Your message')
    await waitFor(() => expect(messageBox).toHaveValue(transcript))
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    await waitFor(() => {
      expect(mocks.sendMessage).toHaveBeenCalledWith(session.id, transcript)
    })
    expect(
      document.querySelector<HTMLInputElement>('#application-full_name'),
    ).toHaveValue('Demo User')
    expect(
      document.querySelector<HTMLInputElement>('#application-occupation'),
    ).toHaveValue('engineering')
  })

  it('highlights the exact required words the user can speak or type', async () => {
    currentDraft = makeDraft({ full_name: null, occupation: null }, [])
    renderApplication()

    expect(await screen.findByText('Speak or type the details shown below')).toBeInTheDocument()
    expect(screen.getByText(/Still needed:/)).toBeInTheDocument()
    expect(screen.getByText(/My full name is \[your name\]/)).toBeInTheDocument()
    expect(screen.getByText(/My occupation is \[occupation\]/)).toBeInTheDocument()
  })

  it('uses the selected language locale when starting speech recognition', async () => {
    renderApplication()
    await screen.findByLabelText('Your message')
    fireEvent.click(screen.getByRole('button', { name: 'Start microphone' }))

    expect(mocks.speechStart).toHaveBeenCalledWith('en-IN')
  })

  it('allows manual editing and clearing, then persists the changed field values', async () => {
    currentDraft = makeDraft(
      { full_name: 'Asha Rao', occupation: 'Teacher' },
      ['full_name', 'occupation'],
    )
    renderApplication()

    await screen.findByLabelText('Your message')
    const fullName = document.querySelector<HTMLInputElement>('#application-full_name')
    if (!fullName) {
      throw new Error('Full name input was not rendered.')
    }
    fireEvent.change(fullName, { target: { value: 'Asha Devi' } })
    fireEvent.click(screen.getByRole('button', { name: 'Clear Full name' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save draft' }))

    await waitFor(() => {
      expect(mocks.updateApplication).toHaveBeenCalledWith(
        session.id,
        expect.objectContaining({ full_name: '', occupation: 'Teacher' }),
        expect.not.arrayContaining(['full_name']),
      )
    })
    expect(document.querySelector<HTMLInputElement>('#application-full_name')).toHaveValue('')
    expect(screen.getAllByText('Missing').length).toBeGreaterThan(0)
  })

  it('keeps unsent text and avoids exposing raw backend errors', async () => {
    mocks.sendMessage.mockRejectedValue(
      new ApiError(
        'The conversation service is not ready yet. Your message was not submitted. Please try again later.',
        503,
        'conversation_provider_unavailable',
      ),
    )
    renderApplication()

    const messageBox = await screen.findByLabelText('Your message')
    fireEvent.change(messageBox, { target: { value: 'Please help me.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Check the refreshed draft and conversation history before sending it again.',
    )
    expect(messageBox).toHaveValue('Please help me.')
  })

  it('refreshes the authoritative draft after a send error without discarding text', async () => {
    const refreshedDraft = makeDraft(
      { full_name: 'Updated Demo', occupation: 'Engineer' },
      ['occupation'],
    )
    mocks.fetchApplication
      .mockResolvedValueOnce(currentDraft)
      .mockResolvedValueOnce(refreshedDraft)
    mocks.sendMessage.mockRejectedValue(
      new ApiError('The request could not be completed.', 500, 'request_failed'),
    )
    renderApplication()

    const messageBox = await screen.findByLabelText('Your message')
    fireEvent.change(messageBox, { target: { value: 'Please continue.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Check the refreshed draft and conversation history before sending it again.',
    )
    expect(messageBox).toHaveValue('Please continue.')
    expect(
      document.querySelector<HTMLInputElement>('#application-full_name'),
    ).toHaveValue('Updated Demo')
  })

  it('resets the saved session from the application page', async () => {
    renderApplication()
    await screen.findByLabelText('Your message')
    fireEvent.click(screen.getByRole('button', { name: 'Delete session' }))

    await waitFor(() => expect(mocks.reset).toHaveBeenCalledOnce())
    expect(mocks.navigate).toHaveBeenCalledWith('/')
  })
})
