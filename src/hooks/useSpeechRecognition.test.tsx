import { act, renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { useSpeechRecognition } from './useSpeechRecognition'
import type {
  SpeechRecognitionCallbacks,
  SpeechRecognitionProvider,
} from '../services/speech/types'

function createProvider(supported = true) {
  let callbacks: SpeechRecognitionCallbacks | undefined
  const stop = vi.fn()
  const cancel = vi.fn()
  const provider: SpeechRecognitionProvider = {
    isSupported: () => supported,
    start: vi.fn((_locale, handlers) => {
      callbacks = handlers
      return { stop, cancel }
    }),
  }
  return {
    provider,
    callbacks: () => callbacks,
    stop,
    cancel,
  }
}

describe('useSpeechRecognition', () => {
  it('passes the selected locale and moves from permission request to an editable transcript', () => {
    const fake = createProvider()
    const { result } = renderHook(() => useSpeechRecognition(fake.provider))

    act(() => result.current.start('hi-IN'))
    expect(result.current.state.status).toBe('requesting')
    expect(fake.provider.start).toHaveBeenCalledWith(
      'hi-IN',
      expect.any(Object),
    )

    act(() => fake.callbacks()?.onStarted())
    expect(result.current.state.status).toBe('listening')
    act(() => fake.callbacks()?.onTranscript('मेरा नाम आशा', false))
    expect(result.current.state.status).toBe('listening')
    act(() => fake.callbacks()?.onTranscript('मेरा नाम आशा', true))
    expect(result.current.state.status).toBe('transcript')
    expect(result.current.transcript).toBe('मेरा नाम आशा')
  })

  it('stops recognition and cancellation discards the transcript', () => {
    const fake = createProvider()
    const { result } = renderHook(() => useSpeechRecognition(fake.provider))

    act(() => result.current.start('en-IN'))
    act(() => fake.callbacks()?.onStarted())
    act(() => result.current.stop())
    expect(result.current.state.status).toBe('processing')
    expect(fake.stop).toHaveBeenCalledOnce()

    act(() => fake.callbacks()?.onTranscript('discard this', true))
    act(() => result.current.cancel())
    expect(result.current.state.status).toBe('idle')
    expect(result.current.transcript).toBe('')
    expect(fake.cancel).toHaveBeenCalled()
    act(() => fake.callbacks()?.onTranscript('stale result', true))
    expect(result.current.transcript).toBe('')
  })

  it('surfaces permission failures and exposes unsupported browsers without starting', () => {
    const fake = createProvider()
    const { result } = renderHook(() => useSpeechRecognition(fake.provider))

    act(() => result.current.start('en-IN'))
    act(() =>
      fake.callbacks()?.onError({
        code: 'permission-denied',
        message: 'Microphone permission was denied.',
      }),
    )
    expect(result.current.state).toMatchObject({
      status: 'error',
      failure: { code: 'permission-denied' },
    })

    const unsupported = createProvider(false)
    const unsupportedHook = renderHook(() =>
      useSpeechRecognition(unsupported.provider),
    )
    expect(unsupportedHook.result.current.state.status).toBe('unsupported')
    act(() => unsupportedHook.result.current.start('en-IN'))
    expect(unsupported.provider.start).not.toHaveBeenCalled()
    act(() => unsupportedHook.result.current.reset())
    expect(unsupportedHook.result.current.state.status).toBe('unsupported')
  })

  it('times out a recognition session and cancels the provider', () => {
    vi.useFakeTimers()
    const fake = createProvider()
    const { result } = renderHook(() => useSpeechRecognition(fake.provider))

    act(() => result.current.start('mr-IN'))
    act(() => vi.advanceTimersByTime(30_000))

    expect(result.current.state).toMatchObject({
      status: 'error',
      failure: { code: 'timeout' },
    })
    expect(fake.cancel).toHaveBeenCalledOnce()
    vi.useRealTimers()
  })
})
