import { useState } from 'react'
import { ArrowLeft, ArrowRight, Info, ShieldCheck } from 'lucide-react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { text } from '../constants/copy'
import { useExperience } from '../context/ExperienceContext'
import { useSession } from '../context/SessionContext'

export default function ConsentPage() {
  const navigate = useNavigate()
  const { language } = useExperience()
  const { session, isRestoring, error, beginWithConsent, clearError } = useSession()
  const [accepted, setAccepted] = useState(false)
  const [isStarting, setIsStarting] = useState(false)

  if (isRestoring) {
    return <p className="workflow-status">{text(language, 'loadingSession')}</p>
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
        {text(language, 'backWelcome')}
      </Link>
      <p className="eyebrow">{text(language, 'beforeBegin')}</p>
      <h1 id="consent-title">{text(language, 'consentTitle')}</h1>
      <p className="workflow-page__intro">
        {text(language, 'consentIntro')}
      </p>

      <div className="consent-notice">
        <span aria-hidden="true" className="consent-notice__icon">
          <Info size={20} />
        </span>
        <div>
          <h2>{text(language, 'consentWhat')}</h2>
          <ul>
            <li>{text(language, 'consentBullet1')}</li>
            <li>{text(language, 'consentBullet2')}</li>
            <li>{text(language, 'consentBullet3')}</li>
            <li>{text(language, 'consentBullet4')}</li>
            <li>{text(language, 'consentBullet5')}</li>
            <li>{text(language, 'consentBullet6')}</li>
            <li>{text(language, 'consentBullet7')}</li>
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
            {text(language, 'retry')}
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
          {text(language, 'agreeText')}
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
          {isStarting ? text(language, 'starting') : text(language, 'agreeContinue')}
          <ArrowRight aria-hidden="true" size={18} />
        </button>
        <Link className="workflow-secondary-link" to="/">
          {text(language, 'decline')}
        </Link>
      </div>
      <p className="workflow-privacy-footnote">
        {text(language, 'withdrawFoot')}
      </p>
    </section>
  )
}
