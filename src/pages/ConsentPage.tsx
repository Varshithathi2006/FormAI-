import { useState } from 'react'
import { ArrowLeft, ArrowRight, Info, ShieldCheck } from 'lucide-react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useSession } from '../context/SessionContext'

export default function ConsentPage() {
  const navigate = useNavigate()
  const { session, isRestoring, error, beginWithConsent, clearError } = useSession()
  const [accepted, setAccepted] = useState(false)
  const [isStarting, setIsStarting] = useState(false)

  if (isRestoring) {
    return <p className="workflow-status">Checking for a saved session…</p>
  }
  if (session?.consent_status === 'granted') {
    return <Navigate to="/application" replace />
  }

  const continueWithConsent = async () => {
    if (!accepted || isStarting) {
      return
    }
    clearError()
    setIsStarting(true)
    try {
      await beginWithConsent()
      navigate('/application')
    } catch {
      // The session provider exposes the service error for an explicit retry.
    } finally {
      setIsStarting(false)
    }
  }

  return (
    <section aria-labelledby="consent-title" className="workflow-page">
      <Link className="workflow-back-link" to="/">
        <ArrowLeft aria-hidden="true" size={18} />
        Back to welcome
      </Link>
      <p className="eyebrow">Before we begin</p>
      <h1 id="consent-title">Your information stays in your control.</h1>
      <p className="workflow-page__intro">
        Please read this before choosing whether to continue. FormAI is a
        prototype to help prepare a savings-account draft.
      </p>

      <div className="consent-notice">
        <span aria-hidden="true" className="consent-notice__icon">
          <Info size={20} />
        </span>
        <div>
          <h2>What this prototype does—and does not do</h2>
          <ul>
            <li>It does not open a bank account or send an application to a bank.</li>
            <li>It does not verify your identity.</li>
            <li>Never share Aadhaar, PAN, passwords, PINs, or OTPs here.</li>
            <li>Information you enter is saved in this local prototype until you reset the session.</li>
            <li>If Groq is configured by the developer, your conversation and current draft details are sent to Groq to prepare responses. Do not enter real customer information.</li>
            <li>Voice input is optional. If you choose to use it, your browser or platform speech service may process microphone audio. FormAI does not store or upload audio; only a transcript you review and choose to send enters the conversation. You can type instead.</li>
            <li>You may withdraw consent; the prototype will clear your draft and conversation.</li>
          </ul>
        </div>
      </div>

      {error && (
        <div className="workflow-error" role="alert">
          <p>{error}</p>
          <button
            className="workflow-retry"
            disabled={!accepted || isStarting}
            onClick={continueWithConsent}
            type="button"
          >
            Retry
          </button>
        </div>
      )}

      <label className="consent-checkbox">
        <input
          checked={accepted}
          onChange={(event) => {
            setAccepted(event.target.checked)
            clearError()
          }}
          type="checkbox"
        />
        <span>
          I have read this notice and agree to use this prototype to prepare a
          draft.
        </span>
      </label>

      <div className="workflow-actions">
        <button
          className="welcome-primary-action"
          disabled={!accepted || isStarting}
          onClick={continueWithConsent}
          type="button"
        >
          <ShieldCheck aria-hidden="true" size={20} />
          {isStarting ? 'Starting…' : 'I agree and continue'}
          <ArrowRight aria-hidden="true" size={18} />
        </button>
        <Link className="workflow-secondary-link" to="/">
          No, return to welcome
        </Link>
      </div>
      <p className="workflow-privacy-footnote">
        You may change your mind later using “Withdraw consent and clear my
        draft”.
      </p>
    </section>
  )
}
