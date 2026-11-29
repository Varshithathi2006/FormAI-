import { useEffect, useState } from 'react'
import { ArrowDown, ArrowRight, Mic2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import AccessibilityToolbar from '../components/common/AccessibilityToolbar'
import ConversationPreview from '../components/common/ConversationPreview'
import HowItWorksSection from '../components/common/HowItWorksSection'
import LanguageSelector from '../components/common/LanguageSelector'
import TrustSection from '../components/common/TrustSection'
import { languages } from '../constants/languages'
import { text } from '../constants/copy'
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
      setSpeechMessage(text(language, 'welcomeAudioUnavailable'))
      return
    }

    const speech = window.speechSynthesis
    if (isSpeaking || speech.speaking) {
      speech.cancel()
      setIsSpeaking(false)
      setSpeechMessage(text(language, 'welcomeAudioStopped'))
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
      setSpeechMessage(text(language, 'welcomeVoiceUnavailable'))
      return
    }

    const utterance = new SpeechSynthesisUtterance(welcomeSpeech[language])
    utterance.lang = selectedLanguage.locale
    if (voice) {
      utterance.voice = voice
    }
    utterance.onstart = () => {
      setIsSpeaking(true)
      setSpeechMessage(text(language, 'welcomeAudioPlaying'))
    }
    utterance.onend = () => {
      setIsSpeaking(false)
      setSpeechMessage(text(language, 'welcomeAudioFinished'))
    }
    utterance.onerror = (event) => {
      setIsSpeaking(false)
      if (event.error === 'canceled' || event.error === 'interrupted') {
        return
      }
      setSpeechMessage(text(language, 'welcomeAudioFailed'))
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
            {text(language, 'welcomeTheme')}
          </p>
          <h1 id="welcome-title">{text(language, 'welcomeTitle')}</h1>
          <p className="welcome-hero__description">
            {text(language, 'welcomeIntro')}
          </p>

          <LanguageSelector />

          <div className="welcome-actions">
            <Link className="welcome-primary-action" to="/consent">
              <Mic2 aria-hidden="true" size={21} />
              {text(language, 'startVoice')}
              <ArrowRight aria-hidden="true" className="welcome-primary-action__arrow" size={19} />
            </Link>
            <button
              className="welcome-secondary-action"
              onClick={scrollToHowItWorks}
              type="button"
            >
              {text(language, 'seeHow')}
              <ArrowDown aria-hidden="true" size={17} />
            </button>
          </div>
          <p className="welcome-hero__reassurance">
            {text(language, 'noRush')}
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
          <strong>{text(language, 'privacyTitle')}</strong> {text(language, 'privacyBody')}
        </p>
      </aside>
    </div>
  )
}
