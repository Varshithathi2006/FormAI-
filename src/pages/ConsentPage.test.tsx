import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ExperienceProvider } from '../context/ExperienceContext'
import ConsentPage from './ConsentPage'

const mocks = vi.hoisted(() => ({
  useSession: vi.fn(),
  beginWithConsent: vi.fn(),
  clearError: vi.fn(),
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

describe('ConsentPage', () => {
  beforeEach(() => {
    mocks.beginWithConsent.mockResolvedValue({ id: 'session-123' })
    mocks.clearError.mockReset()
    mocks.navigate.mockReset()
    mocks.useSession.mockReturnValue({
      session: null,
      isRestoring: false,
      error: null,
      beginWithConsent: mocks.beginWithConsent,
      clearError: mocks.clearError,
    })
  })

  it('requires explicit consent before starting the backend session', async () => {
    render(
      <ExperienceProvider>
        <ConsentPage />
      </ExperienceProvider>,
    )

    expect(
      screen.getByText(/browser or platform speech service may process microphone audio/i),
    ).toBeInTheDocument()
    const continueButton = screen.getByRole('button', { name: /I agree and continue/ })
    expect(continueButton).toBeDisabled()
    expect(mocks.beginWithConsent).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(continueButton)

    await waitFor(() => expect(mocks.beginWithConsent).toHaveBeenCalledOnce())
    expect(mocks.navigate).toHaveBeenCalledWith('/application')
  })
})
