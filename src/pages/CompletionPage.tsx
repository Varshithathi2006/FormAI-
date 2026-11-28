import { useEffect, useState } from 'react'
import { CheckCircle2, Download, RotateCcw } from 'lucide-react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useSession } from '../context/SessionContext'
import type { ApplicationDraft } from '../types/api'
import { fetchApplication } from '../services/api/applicationService'
import { downloadApplicationPdf } from '../services/api/documentService'

export default function CompletionPage() {
  const navigate = useNavigate()
  const { session, isRestoring, reset } = useSession()
  const [application, setApplication] = useState<ApplicationDraft | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isDownloading, setIsDownloading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!session || session.consent_status !== 'granted') {
      setIsLoading(false)
      return
    }
    let active = true
    fetchApplication(session.id)
      .then((draft) => {
        if (active) {
          setApplication(draft)
        }
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : 'Unable to load the approved draft.',
          )
        }
      })
      .finally(() => {
        if (active) {
          setIsLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [session])

  if (isRestoring) {
    return <p className="workflow-status">Restoring your saved session…</p>
  }
  if (!session || session.consent_status !== 'granted') {
    return <Navigate to="/consent" replace />
  }
  if (isLoading) {
    return <p className="workflow-status">Checking your approved draft…</p>
  }
  if (!application || application.approval_status !== 'approved') {
    return <Navigate to="/review" replace />
  }

  const downloadPdf = async () => {
    setError(null)
    setIsDownloading(true)
    try {
      const pdf = await downloadApplicationPdf(session.id)
      const objectUrl = URL.createObjectURL(pdf)
      const link = document.createElement('a')
      link.href = objectUrl
      link.download = 'formai-application-draft.pdf'
      document.body.append(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(objectUrl)
    } catch (downloadError) {
      setError(
        downloadError instanceof Error
          ? downloadError.message
          : 'Unable to create the PDF.',
      )
    } finally {
      setIsDownloading(false)
    }
  }

  const deleteSession = async () => {
    setError(null)
    try {
      await reset()
      navigate('/')
    } catch (resetError) {
      setError(
        resetError instanceof Error
          ? resetError.message
          : 'Unable to delete the session.',
      )
    }
  }

  return (
    <section aria-labelledby="completion-title" className="workflow-page">
      <div aria-hidden="true" className="completion-mark">
        <CheckCircle2 size={32} strokeWidth={1.8} />
      </div>
      <p className="eyebrow">Draft approved</p>
      <h1 id="completion-title">Your draft is ready.</h1>
      <p className="workflow-page__intro">
        Your approved draft is available as a PDF. It is not submitted to a
        bank, and no account has been opened.
      </p>

      <div className="completion-document">
        <div>
          <strong>Savings account application draft</strong>
          <span>Generated when you download · local prototype</span>
        </div>
        <button
          className="welcome-primary-action"
          disabled={isDownloading}
          onClick={downloadPdf}
          type="button"
        >
          <Download aria-hidden="true" size={19} />
          {isDownloading ? 'Preparing PDF…' : 'Download draft PDF'}
        </button>
      </div>

      {error && <div className="workflow-error" role="alert">{error}</div>}

      <div className="workflow-actions">
        <Link className="workflow-secondary-link" to="/review">
          Return to review
        </Link>
        <button className="text-action" onClick={deleteSession} type="button">
          <RotateCcw aria-hidden="true" size={15} />
          Delete session and start over
        </button>
      </div>
    </section>
  )
}
