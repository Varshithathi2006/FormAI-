import { fireEvent, render } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import LanguageSelector from './LanguageSelector'
import { ExperienceProvider } from '../../context/ExperienceContext'

describe('LanguageSelector', () => {
  afterEach(() => {
    window.localStorage.clear()
  })

  it('selects and persists each supported language with a visible indicator', () => {
    const { container } = render(
      <ExperienceProvider>
        <LanguageSelector />
      </ExperienceProvider>,
    )

    const options = [
      ['English', 'en'],
      ['தமிழ்', 'ta'],
      ['हिन्दी', 'hi'],
      ['മലയാളം', 'ml'],
      ['తెలుగు', 'te'],
    ] as const

    const radios = Array.from(
      container.querySelectorAll<HTMLInputElement>('input[type="radio"]'),
    )
    fireEvent.click(radios[1])

    for (const [index, [label, code]] of options.entries()) {
      const radio = radios[index]
      expect(radio.closest('label')).toHaveTextContent(label)
      fireEvent.click(radio)
      expect(radio.checked).toBe(true)
      expect(window.localStorage.getItem('formai-language')).toBe(code)
      expect(radio.closest('.language-option')?.classList.contains('is-selected')).toBe(true)
    }
  })
})
