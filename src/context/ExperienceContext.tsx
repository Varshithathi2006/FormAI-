import {
  createContext,
  useContext,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { languages } from '../constants/languages'
import type { LanguageCode } from '../types/preferences'

type ExperienceContextValue = {
  language: LanguageCode
  setLanguage: (language: LanguageCode) => void
  textSize: number
  increaseTextSize: () => void
  decreaseTextSize: () => void
  highContrast: boolean
  toggleHighContrast: () => void
}

const LANGUAGE_STORAGE_KEY = 'formai-language'
const MIN_TEXT_SIZE = 16
const MAX_TEXT_SIZE = 24
const TEXT_SIZE_STEP = 2

const ExperienceContext = createContext<ExperienceContextValue | null>(null)

function getInitialLanguage(): LanguageCode {
  try {
    const savedLanguage = window.localStorage.getItem(LANGUAGE_STORAGE_KEY)
    if (languages.some(({ code }) => code === savedLanguage)) {
      return savedLanguage as LanguageCode
    }
  } catch {
    // The in-memory preference remains available when storage is disabled.
  }

  return 'en'
}

type ExperienceProviderProps = {
  children: ReactNode
}

export function ExperienceProvider({ children }: ExperienceProviderProps) {
  const [language, setLanguageState] = useState<LanguageCode>(getInitialLanguage)
  const [textSize, setTextSize] = useState(18)
  const [highContrast, setHighContrast] = useState(false)

  const setLanguage = useCallback((nextLanguage: LanguageCode) => {
    setLanguageState(nextLanguage)
    try {
      window.localStorage.setItem(LANGUAGE_STORAGE_KEY, nextLanguage)
    } catch {
      // Keep the selected language in application state for this visit.
    }
  }, [])

  useEffect(() => {
    document.documentElement.style.fontSize = `${textSize}px`
  }, [textSize])

  useEffect(() => {
    const selectedLanguage = languages.find((option) => option.code === language)
    document.documentElement.lang = selectedLanguage?.locale ?? 'en-IN'
  }, [language])

  useEffect(() => {
    document.documentElement.dataset.highContrast = String(highContrast)
  }, [highContrast])

  const value = useMemo<ExperienceContextValue>(
    () => ({
      language,
      setLanguage,
      textSize,
      increaseTextSize: () =>
        setTextSize((current) => Math.min(MAX_TEXT_SIZE, current + TEXT_SIZE_STEP)),
      decreaseTextSize: () =>
        setTextSize((current) => Math.max(MIN_TEXT_SIZE, current - TEXT_SIZE_STEP)),
      highContrast,
      toggleHighContrast: () => setHighContrast((current) => !current),
    }),
    [language, textSize, highContrast],
  )

  return (
    <ExperienceContext.Provider value={value}>
      {children}
    </ExperienceContext.Provider>
  )
}

export function useExperience() {
  const context = useContext(ExperienceContext)
  if (!context) {
    throw new Error('useExperience must be used within an ExperienceProvider')
  }
  return context
}
