import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { ArrowRight, LoaderCircle, Mic, RotateCcw, Send, ShieldAlert, Trash2, Volume2 } from 'lucide-react'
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
import { fieldDescription, fieldLabel, fieldSpeechPrompt, text } from '../constants/copy'
import type { SpeechRecognitionState } from '../services/speech/types'
import { speakText } from '../services/speech/browserSpeechService'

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
  const [speechPlaybackError, setSpeechPlaybackError] = useState<string | null>(null)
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

  const syncApplication = (draft: ApplicationDraft) => {
    setApplication(draft)
    setConfirmedFields(draft.confirmed_fields)
    setValues(
      Object.fromEntries(
        schema.map((field) => [
          field.id,
          draft.application_data[field.id] ?? '',
        ]),
      ),
    )
  }

  if (isRestoring) {
    return <p className="workflow-status">{text(language, 'restoringSession')}</p>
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
      syncApplication(updated)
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
      syncApplication(savedDraft)
      const result = await sendMessage(session.id, content)
      messageProcessed = true
      setMessageText('')
      syncApplication(result.application)
    } catch (sendError) {
      let reason =
        sendError instanceof ApiError
          ? sendError.message
          : 'FormAI could not process that message.'
      try {
        syncApplication(await fetchApplication(session.id))
      } catch {
        reason = `${reason} The saved draft could not be refreshed.`
      }
      try {
        const history = await fetchMessages(session.id)
        setMessages(history.messages)
      } catch {
        setHistoryError(
          'The message result is uncertain because conversation history could not be refreshed.',
        )
      }
      setPageError(
        `${reason} Your text is still here. Check the refreshed draft and conversation history before sending it again.`,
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
      return text(language, 'validated')
    }
    if (status === 'unconfirmed') {
      return text(language, 'collectedCheck')
    }
    if (status === 'invalid') {
      return text(language, 'needsClarification')
    }
    return text(language, 'missing')
  }

  const remainingFieldIds = Array.from(new Set([
    ...(application?.missing_fields ?? []),
    ...Object.entries(application?.field_status ?? {})
      .filter(([, status]) => status.status === 'invalid')
      .map(([fieldId]) => fieldId),
  ])).filter((fieldId) => schema.some((field) => field.id === fieldId))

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

  const readLatestResponse = async () => {
    const latestResponse = [...messages].reverse().find((message) => message.role === 'assistant')
    const selectedLanguage = languages.find((option) => option.code === language)
    if (!latestResponse || !selectedLanguage) {
      return
    }
    setSpeechPlaybackError(null)
    try {
      await speakText(latestResponse.content, selectedLanguage.locale)
    } catch (error) {
      setSpeechPlaybackError(
        error instanceof Error ? error.message : 'Unable to play this response.',
      )
    }
  }

  const speechStatusText = (state: SpeechRecognitionState): string => {
    switch (state.status) {
      case 'idle':
        return speech.isSupported
          ? text(language, 'speechMicOff')
          : text(language, 'speechUnsupported')
      case 'requesting':
        return text(language, 'speechPermission')
      case 'listening':
        return text(language, 'speechListening')
      case 'processing':
        return text(language, 'speechProcessing')
      case 'transcript':
        return text(language, 'speechTranscript')
      case 'unsupported':
        return text(language, 'speechUnsupported')
      case 'error':
        switch (state.failure.code) {
          case 'permission-denied':
            return text(language, 'speechPermissionDenied')
          case 'microphone-unavailable':
            return text(language, 'speechMicrophoneMissing')
          case 'no-speech':
            return text(language, 'speechNoSpeech')
          case 'network':
            return text(language, 'speechNetwork')
          case 'language-unavailable':
            return text(language, 'speechLanguageUnavailable')
          default:
            return text(language, 'speechUnknown')
        }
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
            {text(language, 'retryLoad')}
          </button>
        </section>
      )
    }
    return (
      <p className="workflow-status" role="status">
        <LoaderCircle aria-hidden="true" className="spin" size={18} />
        {text(language, 'loadingDraft')}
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
          {text(language, 'retryLoad')}
        </button>
      </section>
    )
  }

  return (
    <section aria-labelledby="application-title" className="application-workspace">
      <div className="application-workspace__heading">
        <div>
          <p className="eyebrow">{text(language, 'draftPace')}</p>
          <h1 id="application-title">{text(language, 'applicationTitle')}</h1>
          <p>{text(language, 'applicationIntro')}</p>
        </div>
        <span className="draft-status">
          <span aria-hidden="true" />
          {text(language, 'savedPrototype')}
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
              <p className="eyebrow">{text(language, 'savingsAccount')}</p>
              <h2 id="draft-fields-title">{text(language, 'draftDetails')}</h2>
            </div>
            <span className="field-count">
              {application?.missing_fields.length ?? schema.length} {text(language, 'toComplete')}
            </span>
          </div>
          <p className="draft-panel__intro">
            {text(language, 'draftInstructions')}
          </p>

          <form className="draft-form" onSubmit={saveDraft}>
            {schema.map((field) => {
              const status = application?.field_status[field.id]
              const hasError = Boolean(application?.validation_errors[field.id]?.length)
              const inputId = `application-${field.id}`
              return (
                <div className="draft-field" key={field.id}>
                  <label htmlFor={inputId}>
                    {fieldLabel(language, field.id)}
                    {field.required && <span aria-label="required"> *</span>}
                  </label>
                  {field.type === 'select' ? (
                    <select
                      id={inputId}
                      onChange={(event) => changeFieldValue(field.id, event.target.value)}
                      value={values[field.id] ?? ''}
                    >
                      <option value="">{text(language, 'chooseAccount')}</option>
                      {(field.allowed_values ?? []).map((value) => (
                        <option key={value} value={value}>
                          {value === 'savings' ? text(language, 'savingsOption') : value}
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
                  <p className="draft-field__description">
                    {fieldDescription(language, field.id) || field.description}
                  </p>
                  {values[field.id] && (
                    <button
                      aria-label={`${text(language, 'clear')} ${fieldLabel(language, field.id)}`}
                      className="field-clear"
                      onClick={() => changeFieldValue(field.id, '')}
                      type="button"
                    >
                      <Trash2 aria-hidden="true" size={14} />
                      {text(language, 'clear')}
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
                    <span>{text(language, 'checkedDetail')}</span>
                    <span className={`field-state field-state--${status?.status ?? 'missing'}`}>
                      {fieldStatusLabel(field.id)}
                    </span>
                  </label>
                </div>
              )
            })}
            <div className="draft-form__actions">
              <button className="welcome-primary-action" disabled={isSaving} type="submit">
                {isSaving ? text(language, 'saving') : text(language, 'saveDraft')}
                <ArrowRight aria-hidden="true" size={18} />
              </button>
              <button
                className="workflow-secondary-link workflow-secondary-button"
                disabled={isSaving || isSending}
                onClick={goToReview}
                type="button"
              >
                {text(language, 'reviewAll')}
              </button>
            </div>
          </form>
        </section>

        <section aria-labelledby="conversation-title" className="conversation-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">{text(language, 'conversation')}</p>
              <h2 id="conversation-title">{text(language, 'conversationTitle')}</h2>
            </div>
          </div>
          <p className="conversation-panel__notice">
            {text(language, 'conversation')}: <strong>
              {languages.find((option) => option.code === language)?.nativeName ?? 'English'}
            </strong>. {text(language, 'conversationNotice')}
          </p>
          <aside className="required-speech-guide" aria-label={text(language, 'speakRequiredTitle')}>
            <h3>{text(language, 'speakRequiredTitle')}</h3>
            {remainingFieldIds.length > 0 ? (
              <>
                <p>{text(language, 'speakRequiredIntro')}</p>
                <p className="required-speech-guide__remaining">
                  <strong>{text(language, 'speakRequiredRemaining')}:</strong>{' '}
                  {remainingFieldIds.map((fieldId) => fieldLabel(language, fieldId)).join(', ')}
                </p>
                <ul>
                  {remainingFieldIds.map((fieldId) => (
                    <li key={fieldId}>
                      <strong>{fieldLabel(language, fieldId)}:</strong>{' '}
                      <span>{fieldSpeechPrompt(language, fieldId)}</span>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <p className="required-speech-guide__complete">
                {text(language, 'speakRequiredComplete')}
              </p>
            )}
          </aside>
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
                {text(language, 'conversationEmpty')}
              </p>
            ) : (
              messages.map((message) => (
                <article
                  className={`message-bubble message-bubble--${message.role}`}
                  key={message.id}
                  lang={languages.find((option) => option.code === message.language)?.locale}
                >
                  <p className="message-bubble__role">
                    {message.role === 'user' ? text(language, 'you') : 'FormAI'}
                  </p>
                  <p>{message.content}</p>
                </article>
              ))
            )}
            {isSending && (
              <p className="conversation-sending" role="status">
                <LoaderCircle aria-hidden="true" className="spin" size={17} />
                {text(language, 'preparingResponse')}
              </p>
            )}
            <div aria-hidden="true" ref={conversationEndRef} />
          </div>
          {messages.some((message) => message.role === 'assistant') && (
            <div className="speech-playback">
              <button className="workflow-secondary-button" onClick={readLatestResponse} type="button">
                <Volume2 aria-hidden="true" size={17} />
                {text(language, 'readLatest')}
              </button>
              {speechPlaybackError && <p role="status">{speechPlaybackError}</p>}
            </div>
          )}
          <form className="message-form" onSubmit={submitMessage}>
            <div className="message-form__label-row">
              <label htmlFor="conversation-message">{text(language, 'yourMessage')}</label>
              <button
                aria-label={
                  speech.state.status === 'listening'
                    ? text(language, 'stopRecording')
                    : speech.state.status === 'requesting'
                      ? 'Requesting microphone permission'
                      : speech.state.status === 'processing'
                        ? 'Processing speech'
                        : speech.isSupported
                          ? text(language, 'startMic')
                          : text(language, 'voiceUnavailable')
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
                    {text(language, 'stopRecording')}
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
                      ? text(language, 'requestMic')
                      : speech.state.status === 'processing'
                        ? text(language, 'processing')
                        : speech.state.status === 'unsupported'
                          ? text(language, 'voiceUnavailable')
                          : speech.state.status === 'error'
                            ? text(language, 'tryMic')
                            : speech.state.status === 'transcript'
                              ? text(language, 'recordAnother')
                              : text(language, 'startMic')}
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
              placeholder={text(language, 'writeMessage')}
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
                {text(language, 'cancelRecording')}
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
                  {text(language, 'retrySpeech')}
                </button>
              )}
            <p className="message-form__hint">
              {text(language, 'speechPrivacy')}
            </p>
            <button
              className="message-form__send"
              disabled={!messageText.trim() || isSending || speechActive}
              type="submit"
            >
              <Send aria-hidden="true" size={17} />
              {isSending ? text(language, 'sending') : text(language, 'sendMessage')}
            </button>
          </form>
        </section>
      </div>

      <div className="session-controls">
        <p>
          {text(language, 'sessionPrivacy')}
        </p>
        <div>
          <button className="text-action" onClick={withdraw} type="button">
            {text(language, 'withdrawClear')}
          </button>
          <button className="text-action" onClick={resetSession} type="button">
            <RotateCcw aria-hidden="true" size={15} />
            {text(language, 'deleteSession')}
          </button>
        </div>
      </div>
    </section>
  )
}
