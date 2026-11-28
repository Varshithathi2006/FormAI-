import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { ArrowRight, LoaderCircle, Mic, RotateCcw, Send, ShieldAlert, Trash2 } from 'lucide-react'
import { Navigate, useNavigate } from 'react-router-dom'
import type {
  ApplicationDraft,
  ConversationMessage,
  FormField,
} from '../types/api'
import { useExperience } from '../context/ExperienceContext'
import { useSession } from '../context/SessionContext'
import { useSpeechRecognition } from '../hooks/useSpeechRecognition'
import { ApiError } from '../services/api/apiClient'
import {
  fetchApplication,
  fetchFormSchema,
  updateApplication,
} from '../services/api/applicationService'
import { fetchMessages, sendMessage } from '../services/api/conversationService'
import { languages } from '../constants/languages'
import type { SpeechRecognitionState } from '../services/speech/types'

export default function ApplicationPage() {
  const navigate = useNavigate()
  const { language } = useExperience()
  const { session, isRestoring, error: sessionError, withdrawConsent, reset } = useSession()
  const speech = useSpeechRecognition()
  const [schema, setSchema] = useState<FormField[]>([])
  const [application, setApplication] = useState<ApplicationDraft | null>(null)
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [values, setValues] = useState<Record<string, string>>({})
  const [confirmedFields, setConfirmedFields] = useState<string[]>([])
  const [messageText, setMessageText] = useState('')
  const [pageError, setPageError] = useState<string | null>(null)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [isSending, setIsSending] = useState(false)
  const [loadAttempt, setLoadAttempt] = useState(0)
  const conversationEndRef = useRef<HTMLDivElement>(null)
  const messageInputRef = useRef<HTMLTextAreaElement>(null)
  const speechPrefix = useRef('')
  const speechActive = ['requesting', 'listening', 'processing'].includes(
    speech.state.status,
  )

  useEffect(() => {
    if (speech.transcript) {
      setMessageText(
        [speechPrefix.current, speech.transcript].filter(Boolean).join(' '),
      )
    }
    if (speech.state.status === 'transcript' && speech.transcript) {
      messageInputRef.current?.focus()
    }
  }, [speech.state.status, speech.transcript])

  useEffect(() => {
    if (!session || session.consent_status !== 'granted') {
      setIsLoading(false)
      return
    }

    let active = true
    setIsLoading(true)
    Promise.all([
      fetchFormSchema(session.id),
      fetchApplication(session.id),
      fetchMessages(session.id),
    ])
      .then(([fields, draft, history]) => {
        if (!active) {
          return
        }
        setSchema(fields)
        setApplication(draft)
        setConfirmedFields(draft.confirmed_fields)
        setValues(
          Object.fromEntries(
            fields.map((field) => [
              field.id,
              draft.application_data[field.id] ?? '',
            ]),
          ),
        )
        setMessages(history.messages)
        setPageError(null)
      })
      .catch((loadError: unknown) => {
        if (active) {
          setPageError(
            loadError instanceof Error
              ? loadError.message
              : 'Unable to load this application draft.',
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

  useEffect(() => {
    if (conversationEndRef.current?.scrollIntoView) {
      conversationEndRef.current.scrollIntoView({ block: 'nearest' })
    }
  }, [messages, isSending])

  if (isRestoring) {
    return <p className="workflow-status">Restoring your saved session…</p>
  }
  if (!session || session.consent_status !== 'granted') {
    return <Navigate to="/consent" replace />
  }

  const saveDraft = async (event?: FormEvent) => {
    event?.preventDefault()
    setPageError(null)
    setIsSaving(true)
    try {
      const updated = await updateApplication(session.id, values, confirmedFields)
      setApplication(updated)
      setConfirmedFields(updated.confirmed_fields)
      setValues(
        Object.fromEntries(
          schema.map((field) => [
            field.id,
            updated.application_data[field.id] ?? '',
          ]),
        ),
      )
      return true
    } catch (saveError) {
      setPageError(
        saveError instanceof Error
          ? saveError.message
          : 'Unable to save the draft.',
      )
      return false
    } finally {
      setIsSaving(false)
    }
  }

  const submitMessage = async (event: FormEvent) => {
    event.preventDefault()
    const content = messageText.trim()
    if (!content || isSending) {
      return
    }
    setPageError(null)
    setHistoryError(null)
    setIsSending(true)
    speech.reset()
    speechPrefix.current = ''
    let messageProcessed = false
    try {
      const savedDraft = await updateApplication(session.id, values, confirmedFields)
      setApplication(savedDraft)
      setConfirmedFields(savedDraft.confirmed_fields)
      const result = await sendMessage(session.id, content)
      messageProcessed = true
      setMessageText('')
      setApplication(result.application)
      setConfirmedFields(result.application.confirmed_fields)
      setValues(
        Object.fromEntries(
          schema.map((field) => [
            field.id,
            result.application.application_data[field.id] ?? '',
          ]),
        ),
      )
    } catch (sendError) {
      const reason =
        sendError instanceof ApiError
          ? sendError.message
          : 'FormAI could not process that message.'
      setPageError(
        `${reason} Your text is still here. Check the conversation history before sending it again.`,
      )
    } finally {
      setIsSending(false)
    }
    if (messageProcessed) {
      try {
        const history = await fetchMessages(session.id)
        setMessages(history.messages)
      } catch {
        setHistoryError(
          'Your message was processed, but the conversation history could not be refreshed.',
        )
      }
    }
  }

  const retryHistory = async () => {
    setHistoryError(null)
    try {
      const history = await fetchMessages(session.id)
      setMessages(history.messages)
    } catch {
      setHistoryError(
        'Conversation history is still unavailable. Check your connection and retry.',
      )
    }
  }

  const withdraw = async () => {
    setPageError(null)
    try {
      await withdrawConsent()
      navigate('/consent')
    } catch {
      // The session provider exposes the withdrawal error.
    }
  }

  const resetSession = async () => {
    setPageError(null)
    try {
      await reset()
      navigate('/')
    } catch {
      // The session provider exposes the reset error.
    }
  }

  const toggleConfirmation = (fieldId: string) => {
    setConfirmedFields((current) =>
      current.includes(fieldId)
        ? current.filter((value) => value !== fieldId)
        : [...current, fieldId],
    )
  }

  const fieldStatusLabel = (fieldId: string) => {
    const status = application?.field_status[fieldId]?.status ?? 'missing'
    if (status === 'completed') {
      return 'Validated'
    }
    if (status === 'unconfirmed') {
      return 'Collected — check this detail'
    }
    if (status === 'invalid') {
      return 'Needs clarification'
    }
    return 'Missing'
  }

  const startSpeech = () => {
    const selectedLanguage = languages.find((option) => option.code === language)
    if (!selectedLanguage) {
      return
    }
    if (speech.state.status === 'error') {
      setMessageText(speechPrefix.current)
    } else {
      speechPrefix.current = messageText.trim()
    }
    speech.start(selectedLanguage.locale)
  }

  const cancelSpeech = () => {
    speech.cancel()
    setMessageText(speechPrefix.current)
    messageInputRef.current?.focus()
  }

  const speechStatusText = (state: SpeechRecognitionState): string => {
    switch (state.status) {
      case 'idle':
        return speech.isSupported
          ? 'Microphone is off. Start listening or type your message.'
          : 'Speech recognition is not available in this browser. You can type your message instead.'
      case 'requesting':
        return 'Waiting for microphone permission. Allow access in your browser when asked.'
      case 'listening':
        return 'Listening. Speak now, then stop recording when you are finished.'
      case 'processing':
        return 'Processing speech into a transcript…'
      case 'transcript':
        return 'Transcript ready. Review or edit it before sending.'
      case 'unsupported':
        return state.message
      case 'error':
        return state.failure.message
    }
  }

  const handleMessageKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && !speechActive) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  const changeFieldValue = (fieldId: string, value: string) => {
    setValues((current) => ({ ...current, [fieldId]: value }))
    setConfirmedFields((current) => current.filter((id) => id !== fieldId))
  }

  const goToReview = async () => {
    if (await saveDraft()) {
      navigate('/review')
    }
  }

  if (isLoading) {
    if (pageError) {
      return (
        <section className="workflow-page" aria-labelledby="application-load-error">
          <h1 id="application-load-error">Your draft could not be loaded.</h1>
          <div className="workflow-error" role="alert">{pageError}</div>
          <button
            className="welcome-primary-action"
            onClick={() => {
              setPageError(null)
              setLoadAttempt((attempt) => attempt + 1)
            }}
            type="button"
          >
            <RotateCcw aria-hidden="true" size={17} />
            Retry loading
          </button>
        </section>
      )
    }
    return (
      <p className="workflow-status" role="status">
        <LoaderCircle aria-hidden="true" className="spin" size={18} />
        Loading your saved draft…
      </p>
    )
  }

  if (pageError && schema.length === 0) {
    return (
      <section className="workflow-page" aria-labelledby="application-load-error">
        <h1 id="application-load-error">Your draft could not be loaded.</h1>
        <div className="workflow-error" role="alert">{pageError}</div>
        <button
          className="welcome-primary-action"
          onClick={() => {
            setPageError(null)
            setIsLoading(true)
            setLoadAttempt((attempt) => attempt + 1)
          }}
          type="button"
        >
          <RotateCcw aria-hidden="true" size={17} />
          Retry loading
        </button>
      </section>
    )
  }

  return (
    <section aria-labelledby="application-title" className="application-workspace">
      <div className="application-workspace__heading">
        <div>
          <p className="eyebrow">A draft, at your pace</p>
          <h1 id="application-title">Prepare your application.</h1>
          <p>
            Add details you choose to share. Do not enter Aadhaar, PAN,
            passwords, PINs, or OTPs.
          </p>
        </div>
        <span className="draft-status">
          <span aria-hidden="true" />
          Saved in this prototype
        </span>
      </div>

      {(pageError || sessionError) && (
        <div className="workflow-error" role="alert">
          <ShieldAlert aria-hidden="true" size={20} />
          <p>{pageError || sessionError}</p>
        </div>
      )}

      <div className="application-columns">
        <section aria-labelledby="draft-fields-title" className="draft-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">Savings account</p>
              <h2 id="draft-fields-title">Your draft details</h2>
            </div>
            <span className="field-count">
              {application?.missing_fields.length ?? schema.length} to complete
            </span>
          </div>
          <p className="draft-panel__intro">
            Check each detail, then select its confirmation box. Your changes
            are saved only when you choose “Save draft”.
          </p>

          <form className="draft-form" onSubmit={saveDraft}>
            {schema.map((field) => {
              const status = application?.field_status[field.id]
              const hasError = Boolean(application?.validation_errors[field.id]?.length)
              const inputId = `application-${field.id}`
              return (
                <div className="draft-field" key={field.id}>
                  <label htmlFor={inputId}>
                    {field.label}
                    {field.required && <span aria-label="required"> *</span>}
                  </label>
                  {field.type === 'select' ? (
                    <select
                      id={inputId}
                      onChange={(event) => changeFieldValue(field.id, event.target.value)}
                      value={values[field.id] ?? ''}
                    >
                      <option value="">Choose an account type</option>
                      {(field.allowed_values ?? []).map((value) => (
                        <option key={value} value={value}>
                          {value === 'savings' ? 'Savings account' : value}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      autoComplete="off"
                      id={inputId}
                      lang={languages.find((option) => option.code === language)?.locale}
                      maxLength={field.id === 'address' ? 240 : 120}
                      onChange={(event) => changeFieldValue(field.id, event.target.value)}
                      type={field.type === 'date' ? 'date' : field.type === 'tel' ? 'tel' : 'text'}
                      value={values[field.id] ?? ''}
                    />
                  )}
                  <p className="draft-field__description">{field.description}</p>
                  {values[field.id] && (
                    <button
                      aria-label={`Clear ${field.label}`}
                      className="field-clear"
                      onClick={() => changeFieldValue(field.id, '')}
                      type="button"
                    >
                      <Trash2 aria-hidden="true" size={14} />
                      Clear
                    </button>
                  )}
                  {hasError && (
                    <p className="draft-field__error" role="alert">
                      {application?.validation_errors[field.id].join(' ')}
                    </p>
                  )}
                  <label className="field-confirmation">
                    <input
                      checked={confirmedFields.includes(field.id)}
                      disabled={!values[field.id]}
                      onChange={() => toggleConfirmation(field.id)}
                      type="checkbox"
                    />
                    <span>I have checked this detail</span>
                    <span className={`field-state field-state--${status?.status ?? 'missing'}`}>
                      {fieldStatusLabel(field.id)}
                    </span>
                  </label>
                </div>
              )
            })}
            <div className="draft-form__actions">
              <button className="welcome-primary-action" disabled={isSaving} type="submit">
                {isSaving ? 'Saving…' : 'Save draft'}
                <ArrowRight aria-hidden="true" size={18} />
              </button>
              <button
                className="workflow-secondary-link workflow-secondary-button"
                disabled={isSaving || isSending}
                onClick={goToReview}
                type="button"
              >
                Review all details
              </button>
            </div>
          </form>
        </section>

        <section aria-labelledby="conversation-title" className="conversation-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">Conversation</p>
              <h2 id="conversation-title">Tell us in your own words.</h2>
            </div>
          </div>
          <p className="conversation-panel__notice">
            Conversation language: <strong>
              {languages.find((option) => option.code === language)?.nativeName ?? 'English'}
            </strong>. Conversation
            messages and current draft details are processed by the configured
            backend AI provider. Do not enter real customer information.
          </p>
          {historyError && (
            <div className="workflow-error workflow-error--compact" role="status">
              <p>{historyError}</p>
              <button className="workflow-retry" onClick={retryHistory} type="button">
                Retry history
              </button>
            </div>
          )}
          <div aria-live="polite" aria-relevant="additions text" className="conversation-history">
            {messages.length === 0 ? (
              <p className="conversation-history__empty">
                Start by telling FormAI what you would like to include in your
                draft. You can also edit each field directly.
              </p>
            ) : (
              messages.map((message) => (
                <article
                  className={`message-bubble message-bubble--${message.role}`}
                  key={message.id}
                  lang={languages.find((option) => option.code === message.language)?.locale}
                >
                  <p className="message-bubble__role">
                    {message.role === 'user' ? 'You' : 'FormAI'}
                  </p>
                  <p>{message.content}</p>
                </article>
              ))
            )}
            {isSending && (
              <p className="conversation-sending" role="status">
                <LoaderCircle aria-hidden="true" className="spin" size={17} />
                FormAI is preparing a response…
              </p>
            )}
            <div aria-hidden="true" ref={conversationEndRef} />
          </div>
          <form className="message-form" onSubmit={submitMessage}>
            <div className="message-form__label-row">
              <label htmlFor="conversation-message">Your message</label>
              <button
                aria-label={
                  speech.state.status === 'listening'
                    ? 'Stop recording'
                    : speech.state.status === 'requesting'
                      ? 'Requesting microphone permission'
                      : speech.state.status === 'processing'
                        ? 'Processing speech'
                        : speech.isSupported
                          ? 'Start microphone'
                          : 'Speech recognition unavailable'
                }
                aria-pressed={speech.state.status === 'listening'}
                className={`message-form__microphone${speech.state.status === 'listening' ? ' is-listening' : ''}`}
                disabled={
                  isSending ||
                  speech.state.status === 'unsupported' ||
                  speech.state.status === 'requesting' ||
                  speech.state.status === 'processing'
                }
                onClick={
                  speech.state.status === 'listening' ? speech.stop : startSpeech
                }
                type="button"
              >
                {speech.state.status === 'listening' ? (
                  <>
                    <span aria-hidden="true" className="recording-indicator" />
                    Stop recording
                  </>
                ) : (
                  <>
                    {speech.state.status === 'requesting' ||
                    speech.state.status === 'processing' ? (
                      <LoaderCircle aria-hidden="true" className="spin" size={17} />
                    ) : (
                      <Mic aria-hidden="true" size={17} />
                    )}
                    {speech.state.status === 'requesting'
                      ? 'Allow microphone'
                      : speech.state.status === 'processing'
                        ? 'Processing…'
                        : speech.state.status === 'unsupported'
                          ? 'Voice unavailable'
                          : speech.state.status === 'error'
                            ? 'Try microphone again'
                            : speech.state.status === 'transcript'
                              ? 'Record another message'
                              : 'Start microphone'}
                  </>
                )}
              </button>
            </div>
            <textarea
              id="conversation-message"
              ref={messageInputRef}
              lang={languages.find((option) => option.code === language)?.locale}
              maxLength={4000}
              onChange={(event) => setMessageText(event.target.value)}
              onKeyDown={handleMessageKeyDown}
              placeholder="Write a message for FormAI."
              rows={3}
              disabled={isSending || speechActive}
              value={messageText}
            />
            <div
              aria-live="polite"
              className={`speech-status speech-status--${speech.state.status}`}
              role={speech.state.status === 'error' ? 'alert' : 'status'}
            >
              {speechStatusText(speech.state)}
            </div>
            {speechActive && (
              <button
                className="speech-cancel"
                disabled={isSending}
                onClick={cancelSpeech}
                type="button"
              >
                Cancel listening
              </button>
            )}
            {speech.state.status === 'error' &&
              speech.state.failure.code !== 'unsupported' && (
                <button
                  className="workflow-retry speech-retry"
                  disabled={isSending}
                  onClick={startSpeech}
                  type="button"
                >
                  Retry speech recognition
                </button>
              )}
            <p className="message-form__hint">
              Speech recognition may use browser or platform speech services.
              FormAI does not store audio. Only the transcript you choose to send
              enters this conversation. Do not share Aadhaar, PAN, OTPs,
              passwords, PINs, or banking credentials.
            </p>
            <button
              className="message-form__send"
              disabled={!messageText.trim() || isSending || speechActive}
              type="submit"
            >
              <Send aria-hidden="true" size={17} />
              {isSending ? 'Sending…' : 'Send message'}
            </button>
          </form>
        </section>
      </div>

      <div className="session-controls">
        <p>
          You can remove your conversation and draft by withdrawing consent, or
          delete this entire session.
        </p>
        <div>
          <button className="text-action" onClick={withdraw} type="button">
            Withdraw consent and clear my draft
          </button>
          <button className="text-action" onClick={resetSession} type="button">
            <RotateCcw aria-hidden="true" size={15} />
            Delete session
          </button>
        </div>
      </div>
    </section>
  )
}
