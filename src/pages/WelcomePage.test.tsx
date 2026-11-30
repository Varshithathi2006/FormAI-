import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ExperienceProvider } from '../context/ExperienceContext'
import WelcomePage from './WelcomePage'

const mocks = vi.hoisted(() => ({
  useSession: vi.fn(),
  reset: vi.fn(),
  navigate: vi.fn(),
}))

vi.mock('../context/SessionContext', () => ({
  useSession: mocks.useSession,
}))

vi.mock('react-router-dom', () => ({
  Link: ({
    to,
    children,
    ...props
  }: {
    to: string
    children: React.ReactNode
  } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a href={to} {...props}>
      {children}
    </a>
  ),
  useNavigate: () => mocks.navigate,
}))

vi.mock('../components/common/AccessibilityToolbar', () => ({ default: () => null }))
vi.mock('../components/common/ConversationPreview', () => ({ default: () => null }))
vi.mock('../components/common/HowItWorksSection', () => ({ default: () => null }))
vi.mock('../components/common/LanguageSelector', () => ({ default: () => null }))
vi.mock('../components/common/TrustSection', () => ({ default: () => null }))

function renderWelcome() {
  return render(
    <ExperienceProvider>
      <WelcomePage />
    </ExperienceProvider>,
  )
}

describe('WelcomePage saved application actions', () => {
  beforeEach(() => {
    mocks.reset.mockReset().mockResolvedValue(undefined)
    mocks.navigate.mockReset()
    mocks.useSession.mockReturnValue({
      session: {
        id: 'session-123',
        consent_status: 'granted',
      },
      reset: mocks.reset,
    })
  })

  it('resumes a consented session without replacing its primary action', () => {
    renderWelcome()

    expect(
      screen.getByRole('link', { name: /continue your saved application/i }),
    ).toHaveAttribute('href', '/application')
    expect(mocks.reset).not.toHaveBeenCalled()
  })

  it('requires confirmation before deleting the saved session and returning to consent', async () => {
    renderWelcome()

    fireEvent.click(screen.getByRole('button', { name: /start a new application/i }))
    expect(screen.getByText(/permanently delete your saved draft and conversation/i)).toBeInTheDocument()
    expect(mocks.reset).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: /keep my saved draft/i }))
    expect(screen.queryByText(/permanently delete your saved draft and conversation/i)).not.toBeInTheDocument()
    expect(mocks.reset).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: /start a new application/i }))
    fireEvent.click(screen.getByRole('button', { name: /delete draft and continue/i }))

    await waitFor(() => expect(mocks.reset).toHaveBeenCalledOnce())
    expect(mocks.navigate).toHaveBeenCalledWith('/consent')
  })

  it('keeps the user on the welcome page and shows an error when clearing fails', async () => {
    mocks.reset.mockRejectedValueOnce(new Error('Could not clear the saved draft.'))
    renderWelcome()

    fireEvent.click(screen.getByRole('button', { name: /start a new application/i }))
    fireEvent.click(screen.getByRole('button', { name: /delete draft and continue/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Could not clear the saved draft.',
    )
    expect(mocks.navigate).not.toHaveBeenCalled()
  })
})
