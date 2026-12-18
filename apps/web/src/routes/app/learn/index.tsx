import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { PhotoCredits, coverFor } from '@/components/media/photos'
import { Alert } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'
import { ClassCover } from '@/features/dashboard/class-cover'
import { api, unwrap } from '@/lib/api'

export const Route = createFileRoute('/app/learn/')({ component: LearnHome })

/** Parcours 1 entry: the courses the learner's classes follow, school by school. */
function LearnHome() {
  const { t } = useTranslation()
  const courses = useQuery({ queryKey: ['learn', 'courses'], queryFn: () => unwrap(api.GET('/api/v1/learning/courses')) })
  const bySchool = new Map<string, NonNullable<typeof courses.data>>()
  for (const c of courses.data ?? []) bySchool.set(c.school_name, [...(bySchool.get(c.school_name) ?? []), c])
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title={t('learn.title')} description={t('learn.lead')} />
      {courses.isPending ? <Skeleton className="h-56" /> : null}
      {courses.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {courses.isSuccess && courses.data.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-6">{t('learn.empty')}</p>
      ) : null}
      {[...bySchool].map(([school, list]) => (
        <section key={school} aria-labelledby={`school-${list[0]?.school_id}`} className="flex flex-col gap-4">
          {bySchool.size > 1 ? (
            <h2 id={`school-${list[0]?.school_id}`} className="font-display text-xl font-semibold">
              {school}
            </h2>
          ) : (
            <h2 id={`school-${list[0]?.school_id}`} className="sr-only">
              {school}
            </h2>
          )}
          <ul className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
            {list.map((c) => (
              <ClassCover
                key={c.id}
                id={c.id}
                name={c.title}
                languageCode={c.language_code}
                level={c.cefr_level}
                meta={<p>{t('learn.lessons', { count: c.lesson_count })}{c.lesson_count ? ` · ${t('practice.pctDone', { pct: c.progress_pct ?? 0 })}` : ''}</p>}
                footer={
                  <Link
                    to="/app/learn/courses/$courseId"
                    params={{ courseId: c.id }}
                    className="text-primary text-sm font-medium underline-offset-4 hover:underline"
                  >
                    {t('learn.open', { title: c.title })}
                  </Link>
                }
              />
            ))}
          </ul>
        </section>
      ))}
      {courses.data?.length ? <PhotoCredits keys={courses.data.map((c) => coverFor(c.language_code, c.id))} className="text-muted" /> : null}
    </div>
  )
}
