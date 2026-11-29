import { expect, test } from '@playwright/test'

const localeOptions = [
  { code: 'en', locale: 'en-IN', title: 'Your voice is your form.' },
  { code: 'ta', locale: 'ta-IN', title: 'உங்கள் குரலே உங்கள் விண்ணப்பம்.' },
  { code: 'hi', locale: 'hi-IN', title: 'आपकी आवाज़ ही आपका फ़ॉर्म है।' },
  { code: 'ml', locale: 'ml-IN', title: 'നിങ്ങളുടെ ശബ്ദം തന്നെയാണ് നിങ്ങളുടെ ഫോം.' },
  { code: 'te', locale: 'te-IN', title: 'మీ గొంతే మీ ఫారం.' },
]

const completeTranscript =
  'My full name is Demo User One. My date of birth is 15/04/1998. ' +
  'My mobile number is 9876543210. My address is 44 Demo Road. ' +
  'My city is Chennai. My state is Tamil Nadu. My occupation is teaching. ' +
  'My account type is savings account.'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const state = window as Window & {
      __formaiTestTranscript?: string
      __formaiSpeechMode?: string
      __formaiPdfBlobs?: Array<{ size: number; type: string }>
    }
    state.__formaiPdfBlobs = []
    const createObjectURL = URL.createObjectURL.bind(URL)
    URL.createObjectURL = (object) => {
      if (object instanceof Blob) {
        state.__formaiPdfBlobs?.push({ size: object.size, type: object.type })
      }
      return createObjectURL(object)
    }

    class TestSpeechRecognition {
      lang = 'en-IN'
      continuous = false
      interimResults = true
      onresult: ((event: unknown) => void) | null = null
      onerror: ((event: { error: string }) => void) | null = null
      onstart: (() => void) | null = null
      onend: (() => void) | null = null

      start() {
        this.onstart?.()
        window.setTimeout(() => {
          if (state.__formaiSpeechMode === 'denied') {
            this.onerror?.({ error: 'not-allowed' })
            return
          }
          const transcript = state.__formaiTestTranscript ?? ''
          const results = [
            Object.assign([{ transcript, confidence: 0.99 }], {
              isFinal: true,
            }),
          ]
          this.onresult?.({ resultIndex: 0, results })
          this.onend?.()
        }, 20)
      }

      stop() {}
      abort() {}
    }

    Object.assign(window, { SpeechRecognition: TestSpeechRecognition })
  })
})

async function openConsentedApplication(
  page: import('@playwright/test').Page,
) {
  await page.goto('/')
  await page.getByRole('link', { name: /start with your voice/i }).click()
  await page.getByRole('heading', { name: /your information stays in your control/i }).waitFor()
  await page.getByRole('checkbox', { name: /read this notice/i }).check()
  await page.getByRole('button', { name: /i agree and continue/i }).click()
  await page.getByRole('heading', { name: /prepare your application/i }).waitFor()
}

async function sendMessage(
  page: import('@playwright/test').Page,
  message: string,
) {
  await page.getByRole('textbox', { name: /your message/i }).fill(message)
  await page.getByRole('button', { name: /^send message$/i }).click()
  await expect(page.getByRole('button', { name: /^send message$/i })).toBeVisible()
}

test('completes the consent-to-PDF journey through simulated browser speech', async ({
  page,
}) => {
  await page.goto('/')
  for (const option of localeOptions) {
    await page
      .locator('label.language-option')
      .filter({
        has: page.locator(
          `input[name="formai-language"][value="${option.code}"]`,
        ),
      })
      .click()
    await expect(page.locator('html')).toHaveAttribute('lang', option.locale)
    await expect(page.getByRole('heading', { name: option.title })).toBeVisible()
  }
  await page
    .locator('label.language-option')
    .filter({ has: page.locator('input[name="formai-language"][value="en"]') })
    .click()

  await page.getByRole('link', { name: /start with your voice/i }).click()
  await page.getByRole('checkbox', { name: /read this notice/i }).check()
  await page.getByRole('button', { name: /i agree and continue/i }).click()
  await page.getByRole('heading', { name: /prepare your application/i }).waitFor()

  await page.evaluate((transcript) => {
    ;(window as Window & { __formaiTestTranscript?: string }).__formaiTestTranscript =
      transcript
  }, completeTranscript)
  await page.getByRole('button', { name: /start microphone/i }).click()
  await expect(page.getByRole('textbox', { name: /your message/i })).toHaveValue(
    completeTranscript,
  )
  await page.getByRole('button', { name: /send message/i }).click()

  const expectedValues: Record<string, string> = {
    'Full name': 'Demo User One',
    'Date of birth': '1998-04-15',
    'Mobile number': '9876543210',
    Address: '44 Demo Road',
    'City or town': 'Chennai',
    State: 'Tamil Nadu',
    Occupation: 'teaching',
  }
  for (const [label, value] of Object.entries(expectedValues)) {
    await expect(page.getByRole('textbox', { name: new RegExp(label, 'i') })).toHaveValue(
      value,
    )
  }
  await expect(
    page.getByRole('combobox', { name: /account type/i }),
  ).toHaveValue('savings')
  await expect(page.getByText('0 to complete')).toBeVisible()

  await sendMessage(page, 'Correction: My full name is Corrected Demo User.')
  await expect(page.getByRole('textbox', { name: /full name/i })).toHaveValue(
    'Corrected Demo User',
  )
  await sendMessage(page, 'Correction: My mobile number is 9123456789.')
  await expect(page.getByRole('textbox', { name: /mobile number/i })).toHaveValue(
    '9123456789',
  )
  await expect(page.getByRole('textbox', { name: /address/i })).toHaveValue(
    '44 Demo Road',
  )

  await page.reload()
  await expect(page.getByRole('textbox', { name: /full name/i })).toHaveValue(
    'Corrected Demo User',
  )
  await expect(page.getByRole('textbox', { name: /mobile number/i })).toHaveValue(
    '9123456789',
  )

  const confirmations = page.getByRole('checkbox', {
    name: /i have checked this detail/i,
  })
  for (let index = 0; index < await confirmations.count(); index += 1) {
    await confirmations.nth(index).check()
  }
  await page.getByRole('button', { name: /save draft/i }).click()
  await page.getByRole('button', { name: /review all details/i }).click()
  await expect(page.getByRole('heading', { name: /check every detail/i })).toBeVisible()
  await expect(page.getByText('Validated')).toHaveCount(8)

  await page.getByRole('checkbox', {
    name: /i have checked this draft and confirm it is accurate/i,
  }).check()
  await page.getByRole('button', { name: /approve draft/i }).click()
  await expect(page.getByRole('heading', { name: /your draft is ready/i })).toBeVisible()

  const pdfResponse = page.waitForResponse(
    (response) =>
      response.request().method() === 'POST' &&
      response.url().includes('/documents/pdf'),
  )
  await page.getByRole('button', { name: /download draft pdf/i }).click()
  expect((await pdfResponse).status()).toBe(200)
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          (window as Window & {
            __formaiPdfBlobs?: Array<{ size: number; type: string }>
          }).__formaiPdfBlobs ?? [],
      ),
    )
    .toEqual([expect.objectContaining({ type: 'application/pdf', size: expect.any(Number) })])
  const generatedPdf = await page.evaluate(
    () =>
      (window as Window & {
        __formaiPdfBlobs?: Array<{ size: number; type: string }>
      }).__formaiPdfBlobs?.[0],
  )
  expect(generatedPdf?.size).toBeGreaterThan(1000)
})

test('preserves partial input after API failure and clarifies missing fields', async ({
  page,
}) => {
  await openConsentedApplication(page)
  const partialMessage =
    'My name is Partial Demo and my mobile number is 9876543210.'
  await page.getByRole('textbox', { name: /your message/i }).fill(partialMessage)
  await page.route('**/api/sessions/*/messages', async (route) => {
    if (route.request().method() === 'POST') {
      await route.fulfill({
        status: 503,
        contentType: 'application/json',
        body: JSON.stringify({
          detail: {
            code: 'simulated_temporary_outage',
            message: 'Temporary test outage.',
          },
        }),
      })
      return
    }
    await route.continue()
  })
  await page.getByRole('button', { name: /send message/i }).click()
  await expect(page.getByRole('textbox', { name: /your message/i })).toHaveValue(
    partialMessage,
  )
  await expect(page.getByRole('alert')).toBeVisible()

  await page.unroute('**/api/sessions/*/messages')
  await page.getByRole('button', { name: /send message/i }).click()
  await expect(page.getByRole('textbox', { name: /full name/i })).toHaveValue(
    'Partial Demo',
  )
  await expect(page.getByRole('textbox', { name: /mobile number/i })).toHaveValue(
    '9876543210',
  )
  await expect(page.getByText(/6 to complete/i)).toBeVisible()
  await sendMessage(page, 'Yes.')
  await expect(page.locator('article').last()).toContainText(/date of birth/i)
})

test('handles microphone denial and keeps typed entry available', async ({ page }) => {
  await openConsentedApplication(page)
  await page.evaluate(() => {
    ;(window as Window & { __formaiSpeechMode?: string }).__formaiSpeechMode =
      'denied'
  })
  await page.getByRole('button', { name: /start microphone/i }).click()
  await expect(page.getByText(/microphone permission was denied/i)).toBeVisible()
  await expect(
    page.getByRole('textbox', { name: /your message/i }),
  ).toBeEnabled()
  await expect(page.getByRole('button', { name: /send message/i })).toBeDisabled()
  await page.getByRole('textbox', { name: /your message/i }).fill('Typed fallback works.')
  await expect(page.getByRole('button', { name: /send message/i })).toBeEnabled()
})
