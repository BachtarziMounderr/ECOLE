import { describe, expect, it } from 'vitest'
import { pickVoice } from './speech'

const v = (name: string, lang: string, localService = true) => ({ name, lang, localService, default: false })
// A typical French Windows device: the default voice is French, English and German come later.
const DEVICE = [
  v('Microsoft Hortense - French (France)', 'fr-FR'),
  v('Microsoft Zira - English (United States)', 'en-US'),
  v('Microsoft Hazel - English (United Kingdom)', 'en-GB'),
  v('Google UK English Female', 'en-GB', false),
  v('Microsoft Hedda - German (Germany)', 'de-DE'),
]

describe('pickVoice', () => {
  it('never reads English with the French default voice', () => {
    expect(pickVoice(DEVICE, 'en')?.lang).toBe('en-GB')
    expect(pickVoice(DEVICE, 'de')?.name).toBe('Microsoft Hedda - German (Germany)')
  })

  it('prefers the natural (network) voice of the preferred region', () => {
    expect(pickVoice(DEVICE, 'en')?.name).toBe('Google UK English Female')
  })

  it('honours the platform voice only when it belongs to the language', () => {
    expect(pickVoice(DEVICE, 'en', 'en-US')?.name).toBe('Microsoft Zira - English (United States)')
    expect(pickVoice(DEVICE, 'en', 'Microsoft Zira - English (United States)')?.lang).toBe('en-US')
    expect(pickVoice(DEVICE, 'en', 'fr-FR')?.lang).toBe('en-GB')
  })

  it('falls back on any regional variant, and on nothing when the device has none', () => {
    expect(pickVoice([v('Karen', 'en_AU')], 'en')?.name).toBe('Karen')
    expect(pickVoice([v('Hortense', 'fr-FR')], 'de')).toBeNull()
    expect(pickVoice([], 'en')).toBeNull()
  })
})
