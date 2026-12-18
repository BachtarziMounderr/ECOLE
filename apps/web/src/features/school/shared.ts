import type { components } from '@lingua/api-client'
import { queryOptions, useQuery, type QueryClient } from '@tanstack/react-query'
import type { Me } from '@/features/auth/session'
import { api, unwrap } from '@/lib/api'

export type ClassOut = components['schemas']['ClassOut']
export type ClassRef = components['schemas']['ClassRef']
export type StudentOut = components['schemas']['StudentOut']
export type TeacherOut = components['schemas']['TeacherOut']
export type InvitationOut = components['schemas']['InvitationOut']
export type ImportOut = components['schemas']['ImportOut']
export type Permission = 'students.create' | 'students.import_csv' | 'students.invite' | 'content.publish_school'

export const LEVELS = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'] as const
export const PERMISSIONS: Permission[] = ['students.create', 'students.import_csv', 'students.invite', 'content.publish_school']

/** School admins hold every delegable permission; teachers need the grant (RBAC_MATRIX §2). */
export function can(me: Me, permission: Permission): boolean {
  return me.role === 'school_admin' || (me.role === 'teacher' && me.permissions.includes(permission))
}

/** Classes the current staff member works with: the whole school (admin) or their own (teacher). */
export function classesQuery(me: Me) {
  return queryOptions({
    queryKey: ['school', 'classes', 'options', me.role],
    queryFn: async (): Promise<ClassOut[]> => {
      if (me.role === 'teacher') return unwrap(api.GET('/api/v1/teach/classes'))
      const page = await unwrap(api.GET('/api/v1/school/classes', { params: { query: { limit: 100, status: 'active' } } }))
      return page.items
    },
  })
}

export function useClassOptions(me: Me) {
  return useQuery(classesQuery(me))
}

/** Everything under ['school'] (lists, dashboard, class details) is refreshed after a change. */
export async function refreshSchool(queryClient: QueryClient) {
  await queryClient.invalidateQueries({ queryKey: ['school'] })
}

export function languageName(code: string): string {
  try {
    const name = new Intl.DisplayNames(['fr'], { type: 'language' }).of(code)
    return name ? name.charAt(0).toUpperCase() + name.slice(1) : code
  } catch {
    return code
  }
}

export function className(c: Pick<ClassRef, 'name' | 'cefr_level'>): string {
  return `${c.name} (${c.cefr_level})`
}
