/** Speech synthesis in the language being learnt (REQ-CNT-008, CDC §8).
 *
 * Browsers fall back on the system voice (French on most of our learners' devices) when an
 * utterance has no explicit voice, whatever its `lang`: English text was then read with a French
 * voice. A voice of the course language is therefore always chosen explicitly, and nothing is read
 * when the device has none (the caller tells the learner instead). */

type VoiceLike = Pick<SpeechSynthesisVoice, 'name' | 'lang' | 'localService' | 'default'>

/** Preferred regional variants per language; any voice of the language comes next. */
const PREFERRED: Record<string, string[]> = {
  en: ['en-GB', 'en-US', 'en-IE', 'en-AU', 'en-CA'],
  de: ['de-DE', 'de-AT', 'de-CH'],
}

const norm = (tag: string) => tag.replace('_', '-').toLowerCase()
const base = (tag: string) => norm(tag).split('-')[0] ?? ''

/** The voice to read `language` with, or null when the device has none for it.
 * `wanted` is the platform's default voice for the language (a voice name or a BCP 47 tag);
 * it is only honoured when it really is a voice of that language. */
export function pickVoice<V extends VoiceLike>(voices: readonly V[], language: string, wanted?: string | null): V | null {
  const lang = base(language)
  const own = voices.filter((v) => base(v.lang) === lang)
  if (!own.length) return null
  const w = wanted?.trim().toLowerCase()
  if (w) {
    const byName = own.find((v) => v.name.toLowerCase() === w)
    if (byName) return byName
    const byTag = own.filter((v) => norm(v.lang) === w)
    if (byTag.length) return best(byTag)
  }
  for (const tag of PREFERRED[lang] ?? []) {
    const regional = own.filter((v) => norm(v.lang) === norm(tag))
    if (regional.length) return best(regional)
  }
  return best(own)
}

/** Among voices of one language: the network ("natural") voices read better than the local
 * ones on Chrome and Edge; ties keep the browser's order. */
function best<V extends VoiceLike>(voices: V[]): V | null {
  return voices.find((v) => !v.localService) ?? voices[0] ?? null
}

/** Voices load asynchronously on Chrome and Edge: the first `getVoices()` is often empty. */
export function loadVoices(timeoutMs = 1500): Promise<SpeechSynthesisVoice[]> {
  const synth = window.speechSynthesis
  const now = synth.getVoices()
  if (now.length) return Promise.resolve(now)
  return new Promise((resolve) => {
    const done = () => {
      synth.removeEventListener('voiceschanged', done)
      clearTimeout(timer)
      resolve(synth.getVoices())
    }
    const timer = setTimeout(done, timeoutMs)
    synth.addEventListener('voiceschanged', done)
  })
}

export const speechSupported = () => typeof window !== 'undefined' && 'speechSynthesis' in window

export type SpeakResult = 'spoken' | 'unsupported' | 'no_voice'

/** Read `text` aloud with a voice of `language`; `rate` follows the learner's level. */
export async function speakIn(
  text: string,
  language: string,
  options: { rate?: number; voice?: string | null } = {},
): Promise<SpeakResult> {
  if (!speechSupported()) return 'unsupported'
  const voice = pickVoice(await loadVoices(), language, options.voice)
  if (!voice) return 'no_voice'
  const synth = window.speechSynthesis
  synth.cancel()
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.voice = voice
  utterance.lang = voice.lang
  if (options.rate) utterance.rate = options.rate
  synth.speak(utterance)
  return 'spoken'
}
