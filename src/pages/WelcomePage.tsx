import { useEffect, useState } from 'react'
import { ArrowDown, ArrowRight, Mic2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import AccessibilityToolbar from '../components/common/AccessibilityToolbar'
import ConversationPreview from '../components/common/ConversationPreview'
import HowItWorksSection from '../components/common/HowItWorksSection'
import LanguageSelector from '../components/common/LanguageSelector'
import TrustSection from '../components/common/TrustSection'
import { languages } from '../constants/languages'
import { welcomeSpeech } from '../constants/welcomeSpeech'
import { useExperience } from '../context/ExperienceContext'

export default function WelcomePage() {
  const { language } = useExperience()
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [speechMessage, setSpeechMessage] = useState('')

  useEffect(
    () => () => {
      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel()
      }
    },
    [],
  )

  const toggleSpeech = () => {
    if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) {
      setSpeechMessage(
        'Welcome audio is not available in this browser. You can read the welcome instructions on this page.',
      )
      return
    }

    const speech = window.speechSynthesis
    if (isSpeaking || speech.speaking) {
      speech.cancel()
      setIsSpeaking(false)
      setSpeechMessage('Welcome audio stopped.')
      return
    }

    const selectedLanguage = languages.find((option) => option.code === language)
    if (!selectedLanguage) {
      return
    }

    const voices = speech.getVoices()
    const voice = voices.find((candidate) =>
      candidate.lang.toLowerCase().startsWith(language),
    )
    if (voices.length > 0 && !voice) {
      setSpeechMessage(
        `Speech in ${selectedLanguage.name} is not available in this browser. You can read the welcome instructions on this page.`,
      )
      return
    }

    const utterance = new SpeechSynthesisUtterance(welcomeSpeech[language])
    utterance.lang = selectedLanguage.locale
    if (voice) {
      utterance.voice = voice
    }
    utterance.onstart = () => {
      setIsSpeaking(true)
      setSpeechMessage(`Playing welcome instructions in ${selectedLanguage.name}.`)
    }
    utterance.onend = () => {
      setIsSpeaking(false)
      setSpeechMessage('Welcome instructions finished.')
    }
    utterance.onerror = (event) => {
      setIsSpeaking(false)
      if (event.error === 'canceled' || event.error === 'interrupted') {
        return
      }
      setSpeechMessage(
        'Welcome audio could not be played. You can read the welcome instructions on this page.',
      )
    }

    setSpeechMessage('')
    speech.cancel()
    speech.speak(utterance)
  }

  const scrollToHowItWorks = () => {
    const section = document.getElementById('how-it-works')
    section?.scrollIntoView({
      behavior: 'smooth',
      block: 'start',
    })
    section?.focus({ preventScroll: true })
  }

  return (
    <div className="welcome-experience">
      <section aria-labelledby="welcome-title" className="welcome-hero">
        <div className="welcome-hero__copy">
          <p className="welcome-hero__theme">
            <span aria-hidden="true" />
            Everyday access for all
          </p>
          <h1 id="welcome-title">Your voice is your form.</h1>
          <p className="welcome-hero__description">
            Banking applications, made simple. Speak naturally in your
            language, and we&apos;ll help you prepare your application—one
            conversation at a time.
          </p>

          <LanguageSelector />

          <div className="welcome-actions">
            <Link className="welcome-primary-action" to="/consent">
              <Mic2 aria-hidden="true" size={21} />
              Start with your voice
              <ArrowRight aria-hidden="true" className="welcome-primary-action__arrow" size={19} />
            </Link>
            <button
              className="welcome-secondary-action"
              onClick={scrollToHowItWorks}
              type="button"
            >
              See how it works
              <ArrowDown aria-hidden="true" size={17} />
            </button>
          </div>
          <p className="welcome-hero__reassurance">
            No rush. You can ask for help at any time.
          </p>
        </div>

        <div className="welcome-hero__visual">
          <ConversationPreview />
        </div>
      </section>

      <AccessibilityToolbar
        isSpeaking={isSpeaking}
        onToggleSpeech={toggleSpeech}
        speechMessage={speechMessage}
      />

      <HowItWorksSection />
      <TrustSection />

      <aside aria-label="Prototype privacy notice" className="privacy-notice">
        <span aria-hidden="true" className="privacy-notice__mark">
          i
        </span>
        <p>
          <strong>Prototype notice.</strong> FormAI is a prototype. It does not
          open bank accounts, verify identity, or submit applications to banks.
        </p>
      </aside>
    </div>
  )
}
