import { createFileRoute, Link } from '@tanstack/react-router'
import { BookOpen, FileSpreadsheet, Ticket, Users } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Section } from '@/components/layout/page'
import { PhotoCredits, coverFor } from '@/components/media/photos'
import { Alert } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'
import { ClassCover } from '@/features/dashboard/class-cover'
import { Hero, HeroFigures } from '@/features/dashboard/hero'
import { FollowSummary, useFollowDashboard } from '@/features/follow/follow'
import { can, useClassOptions } from '@/features/school/shared'
import { formatNumber } from '@/lib/format'

export const Route = createFileRoute('/teach/')({ component: Home })

function Home() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const classes = useClassOptions(me)
  const follow = useFollowDashboard('teach')
  const list = classes.data ?? []
  const enrolments = list.reduce((n, c) => n + c.students_count, 0)
  const groups = list.reduce((n, c) => n + c.groups.length, 0)
  const actions = [
    { to: '/content/courses' as const, icon: BookOpen, label: t('nav.teacher.courses'), body: t('dashboard.teacher.coursesBody') },
    { to: '/teach/students' as const, icon: Users, label: t('dashboard.teacher.students'), body: t('dashboard.teacher.studentsBody') },
    ...(can(me, 'students.invite')
      ? [{ to: '/teach/invitations' as const, icon: Ticket, label: t('nav.teacher.invitations'), body: t('dashboard.teacher.codesBody') }]
      : []),
    ...(can(me, 'students.import_csv')
      ? [{ to: '/teach/imports' as const, icon: FileSpreadsheet, label: t('nav.teacher.imports'), body: t('dashboard.teacher.importBody') }]
      : []),
  ]
  return (
    <div className="flex flex-col gap-10">
      <Hero photo="hero-teacher" title={t('home.staff.hello', { name: me.first_name })} lead={me.school?.name}>
        {classes.isSuccess ? (
          <HeroFigures
            items={[
              { label: t('dashboard.teacher.classes', { count: list.length }), value: formatNumber(list.length) },
              { label: t('dashboard.teacher.enrolments', { count: enrolments }), value: formatNumber(enrolments) },
              { label: t('dashboard.teacher.groups', { count: groups }), value: formatNumber(groups) },
            ]}
          />
        ) : null}
      </Hero>
      <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <Section title={t('teach.home.classes')}>
          {classes.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
          {classes.isPending ? <Skeleton className="h-56" /> : null}
          {classes.isSuccess && list.length === 0 ? (
            <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-6">{t('teach.home.noClass')}</p>
          ) : null}
          {list.length ? (
            <>
              <ul className="grid gap-5 sm:grid-cols-2">
                {list.map((c) => (
                  <ClassCover
                    key={c.id}
                    id={c.id}
                    name={c.name}
                    languageCode={c.language_code}
                    level={c.cefr_level}
                    meta={
                      <p>
                        {t('teach.home.students', { count: c.students_count })}
                        {c.groups.length ? `, ${t('school.classes.groupsCount', { count: c.groups.length })}` : ''}
                      </p>
                    }
                    footer={
                      <span className="flex flex-wrap gap-x-4 gap-y-1">
                        <Link
                          to="/teach/students"
                          search={{ class: c.id }}
                          className="text-primary text-sm font-medium underline-offset-4 hover:underline"
                        >
                          {t('dashboard.teacher.seeClass', { name: c.name })}
                        </Link>
                        <Link
                          to="/teach/follow/$classId"
                          params={{ classId: c.id }}
                          className="text-primary text-sm font-medium underline-offset-4 hover:underline"
                        >
                          {t('follow.seeClass')}
                        </Link>
                      </span>
                    }
                  />
                ))}
              </ul>
              <PhotoCredits keys={list.map((c) => coverFor(c.language_code, c.id))} className="text-muted" />
            </>
          ) : null}
        </Section>
        <aside className="flex flex-col gap-10" aria-label={t('dashboard.aside')}>
          <section aria-labelledby="actions-title" className="flex flex-col gap-3">
            <h2 id="actions-title" className="font-display text-lg font-semibold">
              {t('dashboard.teacher.actions')}
            </h2>
            <ul className="flex flex-col gap-2">
              {actions.map(({ to, icon: Icon, label, body }) => (
                <li key={to}>
                  <Link
                    to={to}
                    className="border-line bg-surface hover:border-primary/40 flex gap-3 rounded-[var(--radius-lg)] border p-4 transition-colors"
                  >
                    <span className="bg-primary/10 text-primary grid size-9 shrink-0 place-items-center rounded-[var(--radius-md)]">
                      <Icon aria-hidden="true" className="size-5" />
                    </span>
                    <span className="flex flex-col gap-0.5">
                      <span className="font-medium">{label}</span>
                      <span className="text-muted text-sm">{body}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        </aside>
      </div>
      <Section
        title={t('follow.title')}
        description={t('follow.descriptionTeacher')}
        actions={
          <Link to="/teach/follow" className="text-primary text-sm font-medium underline-offset-4 hover:underline">
            {t('follow.open')}
          </Link>
        }
      >
        {follow.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
        {follow.isPending ? <Skeleton className="h-40" /> : null}
        {follow.data ? <FollowSummary space="teach" data={follow.data} compact /> : null}
      </Section>
    </div>
  )
}
