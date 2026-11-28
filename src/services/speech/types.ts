export type SpeechErrorCode =
  | 'unsupported'
  | 'permission-denied'
  | 'microphone-unavailable'
  | 'no-speech'
  | 'network'
  | 'language-unavailable'
  | 'timeout'
  | 'unknown'

export type SpeechCapabilities = {
  speechToText: boolean
  textToSpeech: boolean
  speechToTextNote: string
}

export type SpeechRecognitionController = {
  stop: () => void
  cancel: () => void
}

export type SpeechRecognitionCallbacks = {
  onTranscript: (transcript: string, isFinal: boolean) => void
  onError: (failure: SpeechFailure) => void
  onStarted: () => void
  onEnded: () => void
}

export type SpeechRecognitionProvider = {
  isSupported: () => boolean
  start: (
    locale: string,
    callbacks: SpeechRecognitionCallbacks,
  ) => SpeechRecognitionController
}

export type SpeechFailure = {
  code: SpeechErrorCode
  message: string
}

export type SpeechRecognitionState =
  | { status: 'idle' }
  | { status: 'requesting' }
  | { status: 'listening' }
  | { status: 'processing' }
  | { status: 'transcript' }
  | { status: 'unsupported'; message: string }
  | { status: 'error'; failure: SpeechFailure }
