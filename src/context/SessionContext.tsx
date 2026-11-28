import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { useExperience } from './ExperienceContext'
import { ApiError, clearCsrfToken } from '../services/api/apiClient'
import {
  createSession as createBackendSession,
  fetchSession,
  getStoredSessionId,
  resetSession as resetBackendSession,
  saveConsent,
  storeSessionId,
  updateSessionLanguage,
} from '../services/api/sessionService'
import type { Session } from '../types/api'

type SessionContextValue = {
  session: Session | null
  isRestoring: boolean
  error: string | null
  beginWithConsent: () => Promise<Session>
  withdrawConsent: () => Promise<void>
  clearError: () => void
  reset: () => Promise<void>
  refresh: () => Promise<Session | null>
}

const SessionContext = createContext<SessionContextValue | null>(null)

type SessionProviderProps = {
  children: ReactNode
}

export function SessionProvider({ children }: SessionProviderProps) {
  const { language, setLanguage } = useExperience()
  const [session, setSession] = useState<Session | null>(null)
  const [isRestoring, setIsRestoring] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    const sessionId = getStoredSessionId()
    if (!sessionId) {
      setSession(null)
      return null
    }
    const restored = await fetchSession(sessionId)
    setSession(restored)
    return restored
  }, [])

  useEffect(() => {
    let active = true
    let storedId: string | null
    try {
      storedId = getStoredSessionId()
    } catch (storageError) {
      setError(
        storageError instanceof Error
          ? storageError.message
          : 'Unable to access browser storage.',
      )
      setIsRestoring(false)
      return
    }
    if (!storedId) {
      setIsRestoring(false)
      return
    }
    fetchSession(storedId)
      .then((restored) => {
        if (active) {
          if (language !== restored.selected_language) {
            setLanguage(restored.selected_language)
          }
          setSession(restored)
        }
      })
      .catch((restoreError: unknown) => {
        if (!active) {
          return
        }
        if (
          restoreError instanceof ApiError &&
          (restoreError.status === 401 || restoreError.status === 404)
        ) {
          try {
            storeSessionId(null)
          } catch (storageError) {
            setError(
              storageError instanceof Error
                ? storageError.message
                : 'Unable to clear the expired session.',
            )
          }
        } else {
          setError(
            restoreError instanceof Error
              ? restoreError.message
              : 'Unable to restore the saved session.',
          )
        }
      })
      .finally(() => {
        if (active) {
          setIsRestoring(false)
        }
      })
    return () => {
      active = false
    }
  }, [language, setLanguage])

  useEffect(() => {
    if (!session || session.selected_language === language) {
      return
    }
    let active = true
    updateSessionLanguage(session.id, language)
      .then((updated) => {
        if (active) {
          setSession(updated)
        }
      })
      .catch((updateError: unknown) => {
        if (active) {
          setError(
            updateError instanceof Error
              ? updateError.message
              : 'Unable to update the saved session language.',
          )
        }
      })
    return () => {
      active = false
    }
  }, [language, session])

  const beginWithConsent = useCallback(async () => {
    setError(null)
    try {
      let activeSession = session
      if (!activeSession || activeSession.consent_status === 'withdrawn') {
        activeSession = await createBackendSession(language)
        setSession(activeSession)
      }
      if (activeSession.consent_status !== 'granted') {
        await saveConsent(activeSession.id, true)
        activeSession = await fetchSession(activeSession.id)
        setSession(activeSession)
      }
      return activeSession
    } catch (requestError) {
      const message =
        requestError instanceof Error
          ? requestError.message
          : 'Unable to start a session. Please try again.'
      setError(message)
      throw requestError
    }
  }, [language, session])

  const withdrawConsent = useCallback(async () => {
    if (!session) {
      return
    }
    setError(null)
    try {
      await saveConsent(session.id, false)
      storeSessionId(null)
      clearCsrfToken()
      setSession(null)
    } catch (requestError) {
      const message =
        requestError instanceof Error
          ? requestError.message
          : 'Unable to withdraw consent. Please try again.'
      setError(message)
      throw requestError
    }
  }, [session])

  const reset = useCallback(async () => {
    setError(null)
    if (!session) {
      return
    }
    try {
      await resetBackendSession(session.id)
      setSession(null)
    } catch (requestError) {
      const message =
        requestError instanceof Error
          ? requestError.message
          : 'Unable to reset the session. Please try again.'
      setError(message)
      throw requestError
    }
  }, [session])

  const value = useMemo<SessionContextValue>(
    () => ({
      session,
      isRestoring,
      error,
      beginWithConsent,
      withdrawConsent,
      clearError: () => setError(null),
      reset,
      refresh,
    }),
    [session, isRestoring, error, beginWithConsent, withdrawConsent, reset, refresh],
  )

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export function useSession() {
  const context = useContext(SessionContext)
  if (!context) {
    throw new Error('useSession must be used within a SessionProvider')
  }
  return context
}
