import { useQuery } from '@tanstack/react-query'
import type { components } from '@lingua/api-client'
import { api, unwrap } from '@/lib/api'

export type Overview = components['schemas']['OverviewOut']
export type Situation = components['schemas']['SituationOut']
export type Conversation = components['schemas']['ConversationOut']
export type Message = components['schemas']['MessageOut']
export type Turn = components['schemas']['TurnOut']

export const SPEAK_KEY = ['speak'] as const
export const overviewKey = (lang: string) => [...SPEAK_KEY, lang, 'overview'] as const
export const conversationKey = (id: string) => [...SPEAK_KEY, 'conversation', id] as const

export function useOverview(lang: string | undefined) {
  return useQuery({
    queryKey: overviewKey(lang ?? ''),
    enabled: Boolean(lang),
    queryFn: () => unwrap(api.GET('/api/v1/communication/{lang}', { params: { path: { lang: lang ?? '' } } })),
  })
}

export const CATEGORIES = ['daily_life', 'travel', 'work', 'general_communication'] as const

/** Local draft of the message being written: it survives a failed send or a reload (§16). */
export const draftKey = (id: string) => `lingua.speak.draft.${id}`
