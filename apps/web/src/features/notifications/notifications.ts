import { useQuery } from '@tanstack/react-query'
import type { components } from '@lingua/api-client'
import type { Role } from '@/features/auth/session'
import { api, unwrap } from '@/lib/api'
import { useOnline } from '@/lib/offline/hooks'

export type Notice = components['schemas']['NotificationOut']
export type Preferences = components['schemas']['PreferencesOut']

export const NOTIFICATIONS_KEY = ['notifications'] as const

/** Each space has its own notification page (same component), so the shell stays around it. */
export const NOTIFICATIONS_PATH = {
  student: '/app/notifications',
  teacher: '/teach/notifications',
  school_admin: '/school/notifications',
  super_admin: '/platform/notifications',
} as const satisfies Record<Role, string>

export function useUnreadCount(enabled: boolean) {
  const online = useOnline()
  return useQuery({
    queryKey: [...NOTIFICATIONS_KEY, 'unread'],
    enabled: enabled && online,
    refetchInterval: 120_000,
    queryFn: () => unwrap(api.GET('/api/v1/notifications/unread-count')),
  })
}

/** The in-app path of a notification link, or null: only this origin is ever opened. */
export function inAppPath(url: string | null | undefined): string | null {
  if (!url) return null
  try {
    const target = new URL(url, globalThis.location.origin)
    return target.origin === globalThis.location.origin ? target.pathname + target.search : null
  } catch {
    return null
  }
}
