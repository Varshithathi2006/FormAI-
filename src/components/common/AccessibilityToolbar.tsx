import { Minus, Plus, Volume2, VolumeX } from 'lucide-react'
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
    increaseTextSize,
    decreaseTextSize,
    highContrast,
    toggleHighContrast,
  } = useExperience()

  return (
    <section aria-label="Accessibility controls" className="accessibility-tools">
      <div aria-label="Text size controls" className="accessibility-tools__size">
        <span className="accessibility-tools__label">Text size</span>
        <button
          aria-label="Decrease text size"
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
          aria-label="Increase text size"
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
        High contrast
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
        {isSpeaking ? 'Stop welcome audio' : 'Listen to welcome'}
      </button>
      <p aria-live="polite" className="accessibility-tools__message">
        {speechMessage}
      </p>
    </section>
  )
}
