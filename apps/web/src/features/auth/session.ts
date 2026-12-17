import { queryOptions, type QueryClient } from '@tanstack/react-query'
import { redirect } from '@tanstack/react-router'
import type { components } from '@lingua/api-client'
import { api, ApiError, unwrap } from '@/lib/api'

export type Me = components['schemas']['MeOut']
export type Role = 'super_admin' | 'school_admin' | 'teacher' | 'student'

export const meQuery = queryOptions({
  queryKey: ['me'],
  queryFn: async (): Promise<Me | null> => {
    try {
      return await unwrap(api.GET('/api/v1/me'))
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.code === 'mfa_required')) {
        return null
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
