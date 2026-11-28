import { useCallback, useEffect, useRef, useState } from 'react'
import { browserSpeechRecognitionProvider } from '../services/speech/browserSpeechService'
import type {
  SpeechFailure,
  SpeechRecognitionController,
  SpeechRecognitionProvider,
  SpeechRecognitionState,
} from '../services/speech/types'

const RECOGNITION_TIMEOUT_MS = 30_000

function initialState(provider: SpeechRecognitionProvider): SpeechRecognitionState {
  return provider.isSupported()
    ? { status: 'idle' }
    : {
        status: 'unsupported',
        message: 'This browser does not provide speech recognition. You can type your message instead.',
      }
}

export function useSpeechRecognition(
  provider: SpeechRecognitionProvider = browserSpeechRecognitionProvider,
) {
  const [state, setState] = useState<SpeechRecognitionState>(() =>
    initialState(provider),
  )
  const [transcript, setTranscript] = useState('')
  const controller = useRef<SpeechRecognitionController | null>(null)
  const timeoutId = useRef<number | null>(null)
  const generation = useRef(0)
  const hasFailure = useRef(false)
  const transcriptValue = useRef('')

  const clearTimeoutId = useCallback(() => {
    if (timeoutId.current !== null) {
      window.clearTimeout(timeoutId.current)
      timeoutId.current = null
    }
  }, [])

  const start = useCallback(
    (locale: string) => {
      generation.current += 1
      const currentGeneration = generation.current
      controller.current?.cancel()
      clearTimeoutId()
      hasFailure.current = false
      transcriptValue.current = ''
      setTranscript('')

      if (!provider.isSupported()) {
        setState({
          status: 'unsupported',
          message: 'This browser does not provide speech recognition. You can type your message instead.',
        })
        return
      }

      if (
        typeof window !== 'undefined' &&
        window.isSecureContext === false &&
        window.location.hostname !== 'localhost' &&
        window.location.hostname !== '127.0.0.1'
      ) {
        setState({
          status: 'unsupported',
          message: 'Microphone access requires a secure connection (HTTPS). You can type your message instead.',
        })
        return
      }

      const isCurrent = () => generation.current === currentGeneration
      const fail = (failure: SpeechFailure) => {
        if (!isCurrent()) {
          return
        }
        hasFailure.current = true
        clearTimeoutId()
        setState({ status: 'error', failure })
      }

      setState({ status: 'requesting' })
      timeoutId.current = window.setTimeout(() => {
        if (!isCurrent()) {
          return
        }
        controller.current?.cancel()
        fail({
          code: 'timeout',
          message: 'Speech recognition timed out. Check microphone permission and try again, or type your message.',
        })
      }, RECOGNITION_TIMEOUT_MS)

      try {
        controller.current = provider.start(locale, {
          onTranscript: (value, isFinal) => {
            if (!isCurrent()) {
              return
            }
            transcriptValue.current = value
            setTranscript(value)
            setState({ status: isFinal ? 'transcript' : 'listening' })
          },
          onError: fail,
          onStarted: () => {
            if (isCurrent()) {
              setState({ status: 'listening' })
            }
          },
          onEnded: () => {
            if (!isCurrent() || hasFailure.current) {
              return
            }
            clearTimeoutId()
            setState((current) => {
              if (current.status === 'transcript' || transcriptValue.current.trim()) {
                return { status: 'transcript' }
              }
              const failure: SpeechFailure = {
                code: 'no-speech',
                message: 'No speech was detected. Try again or type your message.',
              }
              hasFailure.current = true
              return { status: 'error', failure }
            })
          },
        })
      } catch {
        fail({
          code: 'unknown',
          message: 'Speech recognition could not start. Check microphone access or type your message.',
        })
      }
    },
    [clearTimeoutId, provider],
  )

  const stop = useCallback(() => {
    if (state.status !== 'listening') {
      return
    }
    setState({ status: 'processing' })
    controller.current?.stop()
  }, [state.status])

  const cancel = useCallback(() => {
    generation.current += 1
    clearTimeoutId()
    controller.current?.cancel()
    controller.current = null
    hasFailure.current = false
    transcriptValue.current = ''
    setTranscript('')
    setState(initialState(provider))
  }, [clearTimeoutId, provider])

  const reset = useCallback(() => {
    generation.current += 1
    clearTimeoutId()
    controller.current?.cancel()
    controller.current = null
    hasFailure.current = false
    transcriptValue.current = ''
    setTranscript('')
    setState(initialState(provider))
  }, [clearTimeoutId, provider])

  useEffect(
    () => () => {
      generation.current += 1
      clearTimeoutId()
      controller.current?.cancel()
    },
    [clearTimeoutId],
  )

  return {
    state,
    transcript,
    isSupported: provider.isSupported(),
    start,
    stop,
    cancel,
    reset,
  }
}
