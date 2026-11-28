import { Check } from 'lucide-react'
import { languages } from '../../constants/languages'
import { useExperience } from '../../context/ExperienceContext'

export default function LanguageSelector() {
  const { language, setLanguage } = useExperience()

  return (
    <fieldset className="language-picker">
      <legend className="language-picker__legend">Choose your language</legend>
      <div className="language-picker__options">
        {languages.map((option) => {
          const isSelected = language === option.code

          return (
            <label
              className={`language-option${isSelected ? ' is-selected' : ''}`}
              key={option.code}
            >
              <input
                checked={isSelected}
                name="formai-language"
                onChange={() => setLanguage(option.code)}
                type="radio"
                value={option.code}
              />
              <span className="language-option__native" lang={option.locale}>
                {option.nativeName}
              </span>
              <span className="language-option__name">{option.name}</span>
              <span aria-hidden="true" className="language-option__check">
                {isSelected && <Check size={14} strokeWidth={2.75} />}
              </span>
            </label>
          )
        })}
      </div>
      <p className="language-picker__note">
        Language choice is a prototype preference. The interface is currently
        shown in English.
      </p>
    </fieldset>
  )
}
