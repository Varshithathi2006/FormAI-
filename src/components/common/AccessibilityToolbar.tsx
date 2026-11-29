import { Minus, Plus, Volume2, VolumeX } from 'lucide-react'
import { text } from '../../constants/copy'
import { useExperience } from '../../context/ExperienceContext'

type AccessibilityToolbarProps = {
  isSpeaking: boolean
  onToggleSpeech: () => void
  speechMessage: string
}

export default function AccessibilityToolbar({
  isSpeaking,
  onToggleSpeech,
  speechMessage,
}: AccessibilityToolbarProps) {
  const {
    textSize,
    language,
    increaseTextSize,
    decreaseTextSize,
    highContrast,
    toggleHighContrast,
  } = useExperience()

  return (
    <section aria-label={text(language, 'accessibilityControls')} className="accessibility-tools">
      <div aria-label={text(language, 'textSize')} className="accessibility-tools__size">
        <span className="accessibility-tools__label">{text(language, 'textSize')}</span>
        <button
          aria-label={text(language, 'decreaseText')}
          className="tool-button tool-button--compact"
          disabled={textSize <= 16}
          onClick={decreaseTextSize}
          type="button"
        >
          <Minus aria-hidden="true" size={17} />
        </button>
        <span aria-live="polite" className="accessibility-tools__size-value">
          {textSize}px
        </span>
        <button
          aria-label={text(language, 'increaseText')}
          className="tool-button tool-button--compact"
          disabled={textSize >= 24}
          onClick={increaseTextSize}
          type="button"
        >
          <Plus aria-hidden="true" size={17} />
        </button>
      </div>
      <button
        aria-pressed={highContrast}
        className={`tool-button${highContrast ? ' is-active' : ''}`}
        onClick={toggleHighContrast}
        type="button"
      >
        <span aria-hidden="true" className="contrast-icon" />
        {text(language, 'highContrast')}
      </button>
      <button
        aria-pressed={isSpeaking}
        className={`tool-button${isSpeaking ? ' is-active' : ''}`}
        onClick={onToggleSpeech}
        type="button"
      >
        {isSpeaking ? (
          <VolumeX aria-hidden="true" size={17} />
        ) : (
          <Volume2 aria-hidden="true" size={17} />
        )}
        {isSpeaking ? text(language, 'stopWelcome') : text(language, 'listenWelcome')}
      </button>
      <p aria-live="polite" className="accessibility-tools__message">
        {speechMessage}
      </p>
    </section>
  )
}
