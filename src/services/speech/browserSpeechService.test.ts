import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  browserSpeechRecognitionProvider,
  getSpeechCapabilities,
} from './browserSpeechService'

class FakeRecognition {
  lang = ''
  continuous = false
  interimResults = false
  onresult: ((event: {
    resultIndex: number
    results: ArrayLike<{ isFinal: boolean; 0: { transcript: string; confidence: number } }>
  }) => void) | null = null
  onerror: ((event: { error: string }) => void) | null = null
  onstart: (() => void) | null = null
  onend: (() => void) | null = null
  start = vi.fn()
  stop = vi.fn()
  abort = vi.fn()
}

afterEach(() => {
  delete window.SpeechRecognition
  delete window.webkitSpeechRecognition
})

describe('browser speech recognition provider', () => {
  it('detects native speech recognition at runtime', () => {
    expect(browserSpeechRecognitionProvider.isSupported()).toBe(false)
    Object.defineProperty(window, 'SpeechRecognition', {
      configurable: true,
      value: FakeRecognition,
    })
    expect(getSpeechCapabilities().speechToText).toBe(true)
    expect(browserSpeechRecognitionProvider.isSupported()).toBe(true)
  })

  it('uses the requested locale and forwards the browser transcript', () => {
    let recognition: FakeRecognition | undefined
    Object.defineProperty(window, 'webkitSpeechRecognition', {
      configurable: true,
      value: class extends FakeRecognition {
        constructor() {
          super()
          recognition = this
        }
      },
    })
    const onTranscript = vi.fn()
    const onStarted = vi.fn()
    const onEnded = vi.fn()

    const controller = browserSpeechRecognitionProvider.start('mr-IN', {
      onTranscript,
      onStarted,
      onEnded,
      onError: vi.fn(),
    })

    expect(recognition?.lang).toBe('mr-IN')
    expect(recognition?.continuous).toBe(false)
    expect(recognition?.interimResults).toBe(true)
    recognition?.onstart?.()
    recognition?.onresult?.({
      resultIndex: 0,
      results: [{ isFinal: true, 0: { transcript: 'माझे नाव आशा', confidence: 0.9 } }],
    })
    recognition?.onend?.()

    expect(onStarted).toHaveBeenCalledOnce()
    expect(onTranscript).toHaveBeenCalledWith('माझे नाव आशा', true)
    expect(onEnded).toHaveBeenCalledOnce()
    controller.cancel()
    expect(recognition?.abort).toHaveBeenCalledOnce()
  })

  it('maps microphone permission errors into user-readable failures', () => {
    let recognitionInstance: FakeRecognition | undefined
    Object.defineProperty(window, 'SpeechRecognition', {
      configurable: true,
      value: class extends FakeRecognition {
        constructor() {
          super()
          recognitionInstance = this
        }
      },
    })
    const permissionError = vi.fn()
    browserSpeechRecognitionProvider.start('en-IN', {
      onTranscript: vi.fn(),
      onStarted: vi.fn(),
      onEnded: vi.fn(),
      onError: permissionError,
    })
    recognitionInstance?.onerror?.({ error: 'not-allowed' })
    expect(permissionError).toHaveBeenCalledWith({
      code: 'permission-denied',
      message: 'Microphone permission was denied. You can type instead.',
    })
  })
})
