import { useQuery } from '@tanstack/react-query'
import type { components } from '@lingua/api-client'
import { LANGUAGES_KEY } from '@/features/learn/languages'
import { api, unwrap } from '@/lib/api'

export type Card = components['schemas']['CardOut']
export type Due = components['schemas']['DueOut']
export type Curve = components['schemas']['CurveOut']
export type NotionDetail = components['schemas']['NotionDetailOut']
export type Rating = 'again' | 'hard' | 'good' | 'easy'

export const MEMORY_KEY = ['memory'] as const

export const dueKey = (lang: string) => [...MEMORY_KEY, lang, 'due'] as const

/** The learner's active languages, and the one shown (from `?lang=`, else the first one). */
export function useMemoryLanguages(requested: string | undefined) {
  const languages = useQuery({ queryKey: LANGUAGES_KEY, queryFn: () => unwrap(api.GET('/api/v1/learning/languages')) })
  const active = languages.data?.languages.filter((l) => !l.archived) ?? []
  const current = active.find((l) => l.language_code === requested) ?? active[0]
  return { languages, active, current }
}

export function useDue(lang: string | undefined, limit = 100) {
  return useQuery({
    queryKey: [...dueKey(lang ?? ''), limit],
    enabled: Boolean(lang),
    queryFn: () => unwrap(api.GET('/api/v1/memory/{lang}/due', { params: { path: { lang: lang ?? '' }, query: { limit } } })),
  })
}

export function newEventId(): string {
  return crypto.randomUUID()
}

export const RATINGS: Rating[] = ['again', 'hard', 'good', 'easy']

export function validateLangSearch(search: Record<string, unknown>): { lang?: string } {
  return typeof search.lang === 'string' && /^[a-z]{2,3}$/.test(search.lang) ? { lang: search.lang } : {}
}
