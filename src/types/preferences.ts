export type LanguageCode = 'en' | 'ta' | 'hi' | 'ml' | 'te' | 'mr' | 'kn'

export type LanguageOption = {
  code: LanguageCode
  name: string
  nativeName: string
  locale: string
}
