import { queryOptions, type QueryClient } from '@tanstack/react-query'
import { redirect } from '@tanstack/react-router'
import type { components } from '@lingua/api-client'
import { api, ApiError, unwrap } from '@/lib/api'

export type Me = components['schemas']['MeOut']
export type Role = 'super_admin' | 'school_admin' | 'teacher' | 'student'

const SNAPSHOT_KEY = 'lingua.offline-profile'
let offlineSession = false

interface Snapshot {
  id: string
  role: string
  first_name: string
  timezone: string
  ui_locale: string
}

/** True when the app opened without a connection, from the learner's local profile. */
export function isOfflineSession(): boolean {
  return offlineSession
}

/** Learners only, and only what the offline shell needs: no e-mail, no last name (DEC-040). */
function saveSnapshot(me: Me): void {
  if (me.role !== 'student' || me.must_change_password) {
    localStorage.removeItem(SNAPSHOT_KEY)
    return
  }
  const snapshot: Snapshot = { id: me.id, role: me.role, first_name: me.first_name, timezone: me.timezone, ui_locale: me.ui_locale }
  localStorage.setItem(SNAPSHOT_KEY, JSON.stringify(snapshot))
}

export function clearSnapshot(): void {
  localStorage.removeItem(SNAPSHOT_KEY)
  offlineSession = false
}

function loadSnapshot(): Me | null {
  try {
    const raw = localStorage.getItem(SNAPSHOT_KEY)
    if (!raw) return null
    const s = JSON.parse(raw) as Snapshot
    if (s.role !== 'student' || typeof s.id !== 'string') return null
    return {
      ...s,
      email: '',
      last_name: '',
      memberships: [],
      mfa_enabled: false,
      must_change_password: false,
      permissions: [],
      school: null,
      username: null,
    }
  } catch {
    return null
  }
}

export const meQuery = queryOptions({
  queryKey: ['me'],
  queryFn: async (): Promise<Me | null> => {
    try {
      const me = await unwrap(api.GET('/api/v1/me'))
      offlineSession = false
      saveSnapshot(me)
      return me
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.code === 'mfa_required')) {
        clearSnapshot()
        return null
      }
      // No network: a learner keeps their offline reviews (docs/OFFLINE_SYNC.md §7).
      const snapshot = err instanceof TypeError ? loadSnapshot() : null
      if (snapshot) {
        offlineSession = true
        return snapshot
      }
      throw err
    }
  },
  staleTime: 60_000,
})

/** Home path of each role's space (docs/ARCHITECTURE.md §4). */
export const HOME_BY_ROLE: Record<Role, string> = {
  student: '/app',
  teacher: '/teach',
  school_admin: '/school',
  super_admin: '/platform',
}

export function homeFor(me: Me): string {
  if (me.must_change_password) return '/first-login'
  return HOME_BY_ROLE[me.role as Role] ?? '/login'
}

/** Route guard: authenticated user with one of the given roles, else redirect. */
export async function requireRole(queryClient: QueryClient, roles: Role[]): Promise<Me> {
  const me = await queryClient.ensureQueryData(meQuery)
  if (!me) throw redirect({ to: '/login' })
  if (me.must_change_password) throw redirect({ to: '/first-login' })
  if (!roles.includes(me.role as Role)) throw redirect({ to: homeFor(me) })
  return me
}
