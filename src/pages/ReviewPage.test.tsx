import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { ApplicationDraft, FormField } from '../types/api'
import { ExperienceProvider } from '../context/ExperienceContext'
import ReviewPage from './ReviewPage'

const mocks = vi.hoisted(() => ({
  useSession: vi.fn(),
  fetchApplication: vi.fn(),
  fetchFormSchema: vi.fn(),
  updateApplication: vi.fn(),
  validateApplication: vi.fn(),
  approveApplication: vi.fn(),
  navigate: vi.fn(),
}))

vi.mock('../context/SessionContext', () => ({
  useSession: mocks.useSession,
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
  validateApplication: mocks.validateApplication,
  approveApplication: mocks.approveApplication,
}))

const session = {
  id: 'session-456',
  selected_language: 'en' as const,
  consent_status: 'granted' as const,
  session_status: 'active' as const,
  current_stage: 'REVIEW_REQUIRED',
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
    occupation: 'Teacher',
  },
  confirmedFields: string[] = ['full_name', 'occupation'],
): ApplicationDraft {
  const missingFields = Object.entries(applicationData)
    .filter(([, value]) => value === null || value === '')
    .map(([fieldId]) => fieldId)
  return {
    id: 'draft-456',
    session_id: session.id,
    form_type: 'savings_account',
    application_data: applicationData,
    confirmed_fields: confirmedFields,
    field_status: {
      full_name: {
        status: !applicationData.full_name
          ? 'missing'
          : confirmedFields.includes('full_name')
            ? 'completed'
            : 'unconfirmed',
        errors: [],
      },
      occupation: {
        status: !applicationData.occupation
          ? 'missing'
          : confirmedFields.includes('occupation')
            ? 'completed'
            : 'unconfirmed',
        errors: [],
      },
    },
    missing_fields: missingFields,
    validation_errors: {},
    validation_status: 'valid',
    approval_status: 'not_approved',
    created_at: '2026-11-28T00:00:00Z',
    updated_at: '2026-11-28T00:00:00Z',
  }
}

function renderReview() {
  return render(
    <ExperienceProvider>
      <ReviewPage />
    </ExperienceProvider>,
  )
}

describe('ReviewPage', () => {
  beforeEach(() => {
    mocks.useSession.mockReturnValue({ session, isRestoring: false })
    mocks.fetchApplication.mockResolvedValue(makeDraft())
    mocks.fetchFormSchema.mockResolvedValue(schema)
    mocks.updateApplication.mockImplementation(
      async (
        _sessionId: string,
        data: Record<string, string | null>,
        confirmedFields: string[] = [],
      ) => makeDraft({ ...makeDraft().application_data, ...data }, confirmedFields),
    )
    mocks.validateApplication.mockResolvedValue({
      valid: true,
      missing_fields: [],
      validation_errors: {},
      field_status: makeDraft().field_status,
    })
    mocks.approveApplication.mockResolvedValue(makeDraft())
    mocks.navigate.mockReset()
    vi.clearAllMocks()
  })

  it('allows edits and clearing before review approval', async () => {
    renderReview()

    await screen.findByRole('heading', { name: 'Check every detail.' })
    const nameInput = document.querySelector<HTMLInputElement>('#review-full_name')
    if (!nameInput) {
      throw new Error('Full name review input was not rendered.')
    }
    fireEvent.change(nameInput, { target: { value: 'Asha Devi' } })
    fireEvent.click(screen.getByRole('button', { name: 'Clear Occupation' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => {
      expect(mocks.updateApplication).toHaveBeenCalledWith(
        session.id,
        expect.objectContaining({ full_name: 'Asha Devi', occupation: '' }),
        [],
      )
    })
    expect(await screen.findByText('Missing:')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Approve draft' })).toBeDisabled()
  })

  it('requires explicit confirmation and then validates and approves the draft', async () => {
    renderReview()
    await screen.findByRole('heading', { name: 'Check every detail.' })

    const approveButton = screen.getByRole('button', { name: 'Approve draft' })
    expect(approveButton).toBeDisabled()
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(approveButton)

    await waitFor(() => expect(mocks.validateApplication).toHaveBeenCalledWith(session.id))
    expect(mocks.approveApplication).toHaveBeenCalledWith(session.id)
    expect(mocks.navigate).toHaveBeenCalledWith('/completion')
  })
})
