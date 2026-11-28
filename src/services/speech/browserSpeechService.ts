import type {
  SpeechCapabilities,
  SpeechErrorCode,
  SpeechFailure,
  SpeechRecognitionCallbacks,
  SpeechRecognitionController,
  SpeechRecognitionProvider,
} from './types'

type RecognitionAlternative = {
  transcript: string
  confidence: number
}

type RecognitionResult = {
  isFinal: boolean
  0: RecognitionAlternative
}

type RecognitionEvent = {
  resultIndex: number
  results: ArrayLike<RecognitionResult>
}

type RecognitionErrorEvent = {
  error: string
}

type BrowserRecognition = {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: RecognitionEvent) => void) | null
  onerror: ((event: RecognitionErrorEvent) => void) | null
  onstart: (() => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type BrowserRecognitionConstructor = new () => BrowserRecognition

declare global {
  interface Window {
    SpeechRecognition?: BrowserRecognitionConstructor
    webkitSpeechRecognition?: BrowserRecognitionConstructor
  }
}

function recognitionConstructor() {
  if (typeof window === 'undefined') {
    return undefined
  }
  return window.SpeechRecognition ?? window.webkitSpeechRecognition
}

export function getSpeechCapabilities(): SpeechCapabilities {
  const speechToText = Boolean(recognitionConstructor())
  const textToSpeech =
    typeof window !== 'undefined' &&
    'speechSynthesis' in window &&
    'SpeechSynthesisUtterance' in window
  return {
    speechToText,
    textToSpeech,
    speechToTextNote: speechToText
      ? 'Speech recognition support and language availability depend on this browser.'
      : 'This browser does not provide speech recognition. You can type instead.',
  }
}

function mapRecognitionError(error: string): SpeechFailure {
  const mapped: Record<string, { code: SpeechErrorCode; message: string }> = {
    'not-allowed': {
      code: 'permission-denied',
      message: 'Microphone permission was denied. You can type instead.',
    },
    'service-not-allowed': {
      code: 'permission-denied',
      message: 'Microphone access is not allowed by this browser.',
    },
    'audio-capture': {
      code: 'microphone-unavailable',
      message: 'No microphone is available. You can type instead.',
    },
    'no-speech': {
      code: 'no-speech',
      message: 'No speech was detected. Try again or type your message.',
    },
    network: {
      code: 'network',
      message: 'The browser speech service could not be reached.',
    },
    'language-not-supported': {
      code: 'language-unavailable',
      message: 'This browser speech service did not accept the selected language. Choose another language or type your message.',
    },
  }
  const result = mapped[error] ?? {
    code: 'unknown' as const,
    message: 'Speech recognition stopped unexpectedly. You can type instead.',
  }
  return result
}

export function startSpeechRecognition(
  locale: string,
  callbacks: SpeechRecognitionCallbacks,
): SpeechRecognitionController {
  const Constructor = recognitionConstructor()
  if (!Constructor) {
    callbacks.onError({
      code: 'unsupported',
      message: 'Speech recognition is not available in this browser. You can type instead.',
    })
    return {
      stop: () => undefined,
      cancel: () => undefined,
    }
  }

  const recognition = new Constructor()
  recognition.lang = locale
  recognition.continuous = false
  recognition.interimResults = true
  let finalTranscript = ''
  recognition.onstart = callbacks.onStarted
  recognition.onend = callbacks.onEnded
  recognition.onresult = (event) => {
    let interimTranscript = ''
    for (let index = event.resultIndex; index < event.results.length; index += 1) {
      const result = event.results[index]
      if (result?.[0]?.transcript) {
        if (result.isFinal) {
          finalTranscript += `${result[0].transcript} `
        } else {
          interimTranscript += `${result[0].transcript} `
        }
      }
    }
    const transcript = `${finalTranscript}${interimTranscript}`.trim()
    if (transcript) {
      callbacks.onTranscript(transcript, !interimTranscript)
    }
  }
  recognition.onerror = (event) => callbacks.onError(mapRecognitionError(event.error))

  try {
    recognition.start()
  } catch (error) {
    callbacks.onError(
      error instanceof DOMException && error.name === 'NotAllowedError'
        ? mapRecognitionError('not-allowed')
        : {
            code: 'unknown',
            message: 'Unable to start speech recognition. You can type instead.',
          },
    )
  }

  return {
    stop: () => {
      try {
        recognition.stop()
      } catch {
        callbacks.onError({
          code: 'unknown',
          message: 'Speech recognition could not be stopped cleanly. You can type your message.',
        })
      }
    },
    cancel: () => {
      try {
        recognition.abort()
      } catch {
        callbacks.onError({
          code: 'unknown',
          message: 'Speech recognition could not be canceled cleanly. You can type your message.',
        })
      }
    },
  }
}

export const browserSpeechRecognitionProvider: SpeechRecognitionProvider = {
  isSupported: () => Boolean(recognitionConstructor()),
  start: startSpeechRecognition,
}

export function speakText(text: string, locale: string): Promise<void> {
  if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) {
    return Promise.reject(
      new Error('Text-to-speech is not available in this browser.'),
    )
  }

  const synth = window.speechSynthesis
  const voices = synth.getVoices()
  const matchingVoice = voices.find((voice) =>
    voice.lang.toLowerCase().startsWith(locale.split('-')[0].toLowerCase()),
  )
  if (voices.length > 0 && !matchingVoice) {
    return Promise.reject(
      new Error('No installed speech voice supports the selected language.'),
    )
  }

  return new Promise((resolve, reject) => {
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = locale
    if (matchingVoice) {
      utterance.voice = matchingVoice
    }
    utterance.onend = () => resolve()
    utterance.onerror = (event) => reject(new Error(`Speech playback failed: ${event.error}.`))
    synth.cancel()
    synth.speak(utterance)
  })
}
