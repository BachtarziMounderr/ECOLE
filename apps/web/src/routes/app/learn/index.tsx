import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { PhotoCredits, coverFor } from '@/components/media/photos'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { buttonVariants } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ClassCover } from '@/features/dashboard/class-cover'
import { languageName } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'
import type { components } from '@lingua/api-client'

type LearnerCourse = components['schemas']['LearnerCourse']

export const Route = createFileRoute('/app/learn/')({ component: LearnHome })

/** « Mes cours »: every class the learner follows (language, level, school, teachers), with the
 * published courses of that class and the progress in each; then the library courses of an
 * autonomous learner (DEC-009). A class whose lessons are not published yet still shows. */
function LearnHome() {
  const { t } = useTranslation()
  const courses = useQuery({ queryKey: ['learn', 'courses'], queryFn: () => unwrap(api.GET('/api/v1/learning/courses')) })
  const memberships = useQuery({ queryKey: ['me', 'memberships'], queryFn: () => unwrap(api.GET('/api/v1/me/memberships')) })
  const classes = (memberships.data ?? []).flatMap((m) => m.classes.map((c) => ({ ...c, school: m.school_name })))
  const list = courses.data ?? []
  const inClass = new Set(classes.map((c) => c.id))
  // Library courses, and any course not tied to a class shown here.
  const others = list.filter((c) => !(c.class_ids ?? []).some((id) => inClass.has(id)))
  const pending = courses.isPending || memberships.isPending
  const failed = courses.isError || memberships.isError
  const nothing = courses.isSuccess && memberships.isSuccess && classes.length === 0 && list.length === 0
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title={t('learn.title')} description={t('learn.lead')} />
      {pending ? <Skeleton className="h-56" /> : null}
      {failed ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {nothing ? (
        <div className="border-line-strong flex flex-col items-start gap-3 rounded-[var(--radius-lg)] border border-dashed p-6">
          <p className="text-muted">{t('learn.empty')}</p>
          <Link to="/app" hash="join" className={buttonVariants({ variant: 'secondary' })}>
            {t('learn.join')}
          </Link>
        </div>
      ) : null}
      {classes.length && courses.isSuccess ? (
        <section aria-labelledby="followed-title" className="flex flex-col gap-4">
          <h2 id="followed-title" className="font-display text-2xl font-semibold">
            {t('learn.followed', { count: classes.length })}
          </h2>
          <ul className="grid gap-6 lg:grid-cols-2">
            {classes.map((c) => (
              <ClassCover
                key={c.id}
                id={c.id}
                name={c.name}
                languageCode={c.language_code}
                level={c.cefr_level}
                meta={
                  <p>
                    {c.school}
                    {c.teachers.length ? `. ${t('dashboard.student.teachers', { count: c.teachers.length, list: c.teachers.join(', ') })}` : ''}
                  </p>
                }
                footer={<ClassCourses courses={list.filter((course) => (course.class_ids ?? []).includes(c.id))} />}
              />
            ))}
          </ul>
        </section>
      ) : null}
      {others.length ? (
        <section aria-labelledby="library-title" className="flex flex-col gap-4">
          <h2 id="library-title" className="font-display text-2xl font-semibold">
            {others.every((c) => c.school_id === null) ? t('learn.library') : t('learn.otherCourses')}
          </h2>
          <ul className="grid gap-6 lg:grid-cols-2">
            {others.map((c) => (
              <ClassCover
                key={c.id}
                id={c.id}
                name={c.title}
                languageCode={c.language_code}
                level={c.cefr_level}
                meta={<p>{c.school_name}</p>}
                footer={<CourseLine course={c} showTitle={false} />}
              />
            ))}
          </ul>
        </section>
      ) : null}
      {classes.length || others.length ? (
        <PhotoCredits
          keys={[...classes.map((c) => coverFor(c.language_code, c.id)), ...others.map((c) => coverFor(c.language_code, c.id))]}
          className="text-muted"
        />
      ) : null}
    </div>
  )
}

function ClassCourses({ courses }: { courses: LearnerCourse[] }) {
  const { t } = useTranslation()
  if (!courses.length) return <p className="bg-soft rounded-[var(--radius-md)] p-4 text-sm">{t('learn.preparing')}</p>
  return (
    <ul className="divide-line flex flex-col divide-y">
      {courses.map((course) => (
        <li key={course.id} className="py-3 first:pt-0 last:pb-0">
          <CourseLine course={course} showTitle />
        </li>
      ))}
    </ul>
  )
}

/** One course: lessons, progress bar and the way in. */
function CourseLine({ course: c, showTitle }: { course: LearnerCourse; showTitle: boolean }) {
  const { t } = useTranslation()
  const started = c.validated_count > 0
  const finished = c.lesson_count > 0 && c.validated_count >= c.lesson_count
  return (
    <div className="flex flex-col gap-2">
      {showTitle ? (
        <p className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">{c.title}</span>
          <LevelBadge level={c.cefr_level} />
          <span className="text-muted text-sm">{languageName(c.language_code)}</span>
        </p>
      ) : null}
      {c.lesson_count ? (
        <>
          <p className="text-muted text-sm">
            {t('learn.progress', { done: c.validated_count, count: c.lesson_count })}
          </p>
          <div
            role="progressbar"
            aria-label={t('learn.progressOf', { title: c.title })}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={c.progress_pct}
            className="bg-sunken h-2 overflow-hidden rounded-full"
          >
            <div className="bg-primary h-full rounded-full" style={{ width: `${c.progress_pct}%` }} />
          </div>
        </>
      ) : (
        <p className="text-muted text-sm">{t('learn.noLessonYet')}</p>
      )}
      <Link
        to="/app/learn/courses/$courseId"
        params={{ courseId: c.id }}
        aria-label={t('learn.open', { title: c.title })}
        className={`${buttonVariants({ variant: started && !finished ? 'primary' : 'secondary', size: 'sm' })} mt-1 self-start`}
      >
        {finished ? t('learn.review') : started ? t('learn.continue') : t('learn.start')}
      </Link>
    </div>
  )
}
