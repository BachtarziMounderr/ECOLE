import type { components } from '@lingua/api-client'
import { useQuery, type QueryClient } from '@tanstack/react-query'
import type { Me } from '@/features/auth/session'
import { can } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'

export type CourseSummary = components['schemas']['CourseSummary']
export type CourseDetail = components['schemas']['CourseDetail']
export type LessonSummary = components['schemas']['LessonSummary']
export type LessonDetail = components['schemas']['LessonDetail']
export type BlockOut = components['schemas']['BlockOut']
export type ExerciseOut = components['schemas']['ExerciseOut']
export type NotionOut = components['schemas']['NotionOut']
export type NotionRef = components['schemas']['NotionRef']
export type AssignmentOut = components['schemas']['AssignmentOut']
export type DocumentOut = components['schemas']['DocumentOut']
export type AIJobOut = components['schemas']['AIJobOut']
export type LibraryCourse = components['schemas']['LibraryCourse']

export type Scope = CourseSummary['scope']
export type ExerciseType = ExerciseOut['type']
export type BlockKind = BlockOut['kind']

export const EXERCISE_TYPES: ExerciseType[] = [
  'mcq',
  'fill_blank',
  'short_answer',
  'matching',
  'ordering',
  'listening_mcq',
  'free_text',
  'flashcard',
]
export const GENERATED_TYPES = EXERCISE_TYPES.filter((t) => t !== 'flashcard')
export const BLOCK_KINDS: BlockKind[] = ['text', 'example', 'vocabulary_list', 'audio_tts', 'document']
export const SKILLS = ['vocabulary', 'grammar', 'reading', 'listening', 'writing'] as const

/** Who may author what (DEC-063); the server checks again on every call. */
export function creatableScopes(me: Me): Scope[] {
  if (me.role === 'super_admin') return ['global']
  if (me.role === 'school_admin') return ['school', 'class']
  return can(me, 'content.publish_school') ? ['class', 'school'] : ['class']
}

export function isStaff(me: Me): boolean {
  return me.role === 'school_admin' || me.role === 'teacher'
}

/** Languages an author can create content in: the platform's (super-admin), the school's
 * (admin) or those of the teacher's classes. */
export function useLanguageOptions(me: Me) {
  return useQuery({
    queryKey: ['content', 'languages', me.role],
    queryFn: async (): Promise<string[]> => {
      if (me.role === 'super_admin') {
        const languages = await unwrap(api.GET('/api/v1/platform/languages'))
        return languages.filter((l) => l.is_active).map((l) => l.code)
      }
      if (me.role === 'school_admin') {
        const school = await unwrap(api.GET('/api/v1/school'))
        return school.languages.filter((l) => l.is_active).map((l) => l.code)
      }
      const classes = await unwrap(api.GET('/api/v1/teach/classes'))
      return [...new Set(classes.map((c) => c.language_code))].sort()
    },
  })
}

/** The ids in their new order after moving one entry up (-1) or down (+1). */
export function moved(ids: string[], index: number, delta: number): string[] {
  const next = [...ids]
  const [id] = next.splice(index, 1)
  if (id !== undefined) next.splice(index + delta, 0, id)
  return next
}

export function courseQueryKey(id: string) {
  return ['content', 'course', id] as const
}

export function lessonQueryKey(id: string) {
  return ['content', 'lesson', id] as const
}

export async function refreshContent(queryClient: QueryClient) {
  await queryClient.invalidateQueries({ queryKey: ['content'] })
}

/** Readable text of a server problem's field errors (`not_publishable`, `invalid_exercise`…). */
export function fieldErrors(err: unknown): string[] {
  const problem = (err as { problem?: { errors?: { message: string }[] } } | null)?.problem
  return problem?.errors?.map((e) => e.message).filter(Boolean) ?? []
}
