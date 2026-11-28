import { useEffect, useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, CheckCircle2, LoaderCircle, Save, Trash2 } from 'lucide-react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import type { ApplicationDraft, FormField } from '../types/api'
import { useSession } from '../context/SessionContext'
import {
  approveApplication,
  fetchApplication,
  fetchFormSchema,
  updateApplication,
  validateApplication,
} from '../services/api/applicationService'

export default function ReviewPage() {
  const navigate = useNavigate()
  const { session, isRestoring } = useSession()
  const [draft, setDraft] = useState<ApplicationDraft | null>(null)
  const [fields, setFields] = useState<FormField[]>([])
  const [confirmed, setConfirmed] = useState(false)
  const [isLoading, setIsLoading] = useState(true)
  const [isApproving, setIsApproving] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [values, setValues] = useState<Record<string, string>>({})
  const [confirmedFields, setConfirmedFields] = useState<string[]>([])
  const [loadAttempt, setLoadAttempt] = useState(0)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!session || session.consent_status !== 'granted') {
      setIsLoading(false)
      return
    }
    let active = true
    Promise.all([fetchApplication(session.id), fetchFormSchema(session.id)])
      .then(([application, schema]) => {
        if (active) {
          setDraft(application)
          setFields(schema)
          setConfirmedFields(application.confirmed_fields)
          setValues(
            Object.fromEntries(
              schema.map((field) => [
                field.id,
                application.application_data[field.id] ?? '',
              ]),
            ),
          )
          setError(null)
        }
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : 'Unable to load the application draft.',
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
  }, [session, loadAttempt])

  if (isRestoring) {
    return <p className="workflow-status">Restoring your saved session…</p>
  }
  if (!session || session.consent_status !== 'granted') {
    return <Navigate to="/consent" replace />
  }

  const reviewAndApprove = async () => {
    if (!draft || !confirmed || isApproving) {
      return
    }
    setError(null)
    setIsApproving(true)
    try {
      const saved = await updateApplication(session.id, values, confirmedFields)
      setDraft(saved)
      setValues(
        Object.fromEntries(
          fields.map((field) => [
            field.id,
            saved.application_data[field.id] ?? '',
          ]),
        ),
      )
      const validation = await validateApplication(session.id)
      if (!validation.valid) {
        setError('Some details are missing or need correction. Review the highlighted fields.')
        setIsApproving(false)
        return
      }
      await updateApplication(
        session.id,
        saved.application_data,
        fields
          .map((field) => field.id)
          .filter((fieldId) => Boolean(saved.application_data[fieldId])),
      )
      await approveApplication(session.id)
      navigate('/completion')
    } catch (approveError) {
      setError(
        approveError instanceof Error
          ? approveError.message
          : 'Unable to approve the draft.',
      )
      setIsApproving(false)
    }
  }

  const saveReviewChanges = async (event?: FormEvent) => {
    event?.preventDefault()
    if (!draft || isSaving) {
      return
    }
    setError(null)
    setIsSaving(true)
    try {
      const updated = await updateApplication(session.id, values, confirmedFields)
      setDraft(updated)
      setConfirmedFields(updated.confirmed_fields)
      setValues(
        Object.fromEntries(
          fields.map((field) => [
            field.id,
            updated.application_data[field.id] ?? '',
          ]),
        ),
      )
    } catch (saveError) {
      setError(
        saveError instanceof Error
          ? saveError.message
          : 'Unable to save these changes.',
      )
    } finally {
      setIsSaving(false)
    }
  }

  const hasChanges = fields.some(
    (field) => (values[field.id] ?? '') !== (draft?.application_data[field.id] ?? ''),
  )

  if (isLoading) {
    return (
      <p className="workflow-status" role="status">
        <LoaderCircle aria-hidden="true" className="spin" size={18} />
        Loading your draft for review…
      </p>
    )
  }

  return (
    <section aria-labelledby="review-title" className="workflow-page workflow-page--wide">
      <Link className="workflow-back-link" to="/application">
        <ArrowLeft aria-hidden="true" size={18} />
        Back to your draft
      </Link>
      <p className="eyebrow">Review before approval</p>
      <h1 id="review-title">Check every detail.</h1>
      <p className="workflow-page__intro">
        This draft is for your review only. Approving it creates a downloadable
        prototype PDF; it does not send anything to a bank.
      </p>

      {error && (
        <div className="workflow-error" role="alert">
          <p>{error}</p>
          {!draft && (
            <button
              className="workflow-retry"
              onClick={() => {
                setError(null)
                setIsLoading(true)
                setLoadAttempt((attempt) => attempt + 1)
              }}
              type="button"
            >
              Retry loading
            </button>
          )}
        </div>
      )}

      {!draft || fields.length === 0 ? (
        <div className="workflow-error" role="alert">
          The saved draft could not be loaded from the backend.
        </div>
      ) : (
        <>
          <form className="review-list" onSubmit={saveReviewChanges}>
            {fields.map((field) => (
              <div className="review-list__row" key={field.id}>
                <label htmlFor={`review-${field.id}`}>{field.label}</label>
                <div className="review-list__value">
                  {field.type === 'select' ? (
                    <select
                      id={`review-${field.id}`}
                      onChange={(event) => {
                        setValues((current) => ({ ...current, [field.id]: event.target.value }))
                        setConfirmedFields((current) => current.filter((id) => id !== field.id))
                      }}
                      value={values[field.id] ?? ''}
                    >
                      <option value="">Not provided</option>
                      {(field.allowed_values ?? []).map((value) => (
                        <option key={value} value={value}>{value}</option>
                      ))}
                    </select>
                  ) : (
                    <input
                      id={`review-${field.id}`}
                      maxLength={field.id === 'address' ? 240 : 120}
                      onChange={(event) => {
                        setValues((current) => ({ ...current, [field.id]: event.target.value }))
                        setConfirmedFields((current) => current.filter((id) => id !== field.id))
                      }}
                      type={field.type === 'date' ? 'date' : field.type === 'tel' ? 'tel' : 'text'}
                      value={values[field.id] ?? ''}
                    />
                  )}
                  <span className={`field-state field-state--${draft.field_status[field.id]?.status ?? 'missing'}`}>
                    {draft.field_status[field.id]?.status === 'completed'
                      ? 'Validated'
                      : draft.field_status[field.id]?.status === 'unconfirmed'
                        ? 'Needs confirmation'
                        : draft.field_status[field.id]?.status === 'invalid'
                          ? 'Needs correction'
                          : 'Missing'}
                  </span>
                  {values[field.id] && (
                    <button
                      aria-label={`Clear ${field.label}`}
                      className="field-clear"
                      onClick={() => {
                        setValues((current) => ({ ...current, [field.id]: '' }))
                        setConfirmedFields((current) => current.filter((id) => id !== field.id))
                      }}
                      type="button"
                    >
                      <Trash2 aria-hidden="true" size={14} />
                      Clear
                    </button>
                  )}
                  {draft.validation_errors[field.id]?.map((message) => (
                    <span className="draft-field__error" key={message}>{message}</span>
                  ))}
                </div>
              </div>
            ))}
            <div className="review-save-row">
              <button
                className="workflow-secondary-button"
                disabled={!hasChanges || isSaving || isApproving}
                type="submit"
              >
                <Save aria-hidden="true" size={17} />
                {isSaving ? 'Saving changes…' : 'Save changes'}
              </button>
            </div>
          </form>

          {draft.missing_fields.length > 0 && (
            <div className="review-attention" role="status">
              <strong>Still needed:</strong>{' '}
              {fields
                .filter((field) => draft.missing_fields.includes(field.id))
                .map((field) => field.label)
                .join(', ')}
            </div>
          )}

          <label className="consent-checkbox review-confirmation">
            <input
              checked={confirmed}
              onChange={(event) => setConfirmed(event.target.checked)}
              type="checkbox"
            />
            <span>
              I have reviewed these details and explicitly confirm this
              application draft. Approval creates a local prototype PDF only;
              nothing is sent to a bank.
            </span>
          </label>

          <div className="workflow-actions">
            <button
              className="welcome-primary-action"
              disabled={
                !confirmed ||
                isApproving ||
                isSaving ||
                hasChanges ||
                Boolean(draft.missing_fields.length) ||
                Object.keys(draft.validation_errors).length > 0
              }
              onClick={reviewAndApprove}
              type="button"
            >
              <CheckCircle2 aria-hidden="true" size={19} />
              {isApproving ? 'Checking draft…' : 'Approve draft'}
              <ArrowRight aria-hidden="true" size={18} />
            </button>
            <Link className="workflow-secondary-link" to="/application">
              Return to conversation
            </Link>
          </div>
        </>
      )}
    </section>
  )
}
