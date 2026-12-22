import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowRight, BookOpen, FileSpreadsheet, Link2, Ticket, Users } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { AlertsPanel, DifficultNotionsPanel, FollowBlock } from '@/features/dashboard/follow-panels'
import { DashboardBody, HERO_ACTION, Hero, HeroFigures, Panel } from '@/features/dashboard/hero'
import { useFollowDashboard } from '@/features/follow/follow'
import { can, languageName, useClassOptions, type ClassOut } from '@/features/school/shared'
import { canInvite, CreateCourseDialog, InviteDialog } from '@/features/teach/invite'
import { formatNumber } from '@/lib/format'
import { schoolPhotoKey, themeFor } from '@/lib/school-theme'

export const Route = createFileRoute('/teach/')({ component: Home })

function Home() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const theme = themeFor(me)
  const classes = useClassOptions(me)
  const follow = useFollowDashboard('teach')
  const list = classes.data ?? []
  const enrolments = list.reduce((n, c) => n + c.students_count, 0)
  const groups = list.reduce((n, c) => n + c.groups.length, 0)
  const activity = new Map((follow.data?.classes ?? []).map((c) => [c.id, c]))
  const [creating, setCreating] = useState(false)
  const [inviting, setInviting] = useState<ClassOut | null>(null)
  const actions = [
    { to: '/content/courses' as const, icon: BookOpen, label: t('nav.teacher.courses'), body: t('dashboard.teacher.coursesBody') },
    { to: '/teach/students' as const, icon: Users, label: t('dashboard.teacher.students'), body: t('dashboard.teacher.studentsBody') },
    { to: '/teach/invitations' as const, icon: Ticket, label: t('nav.teacher.invitations'), body: t('dashboard.teacher.codesBody') },
    ...(can(me, 'students.import_csv')
      ? [{ to: '/teach/imports' as const, icon: FileSpreadsheet, label: t('nav.teacher.imports'), body: t('dashboard.teacher.importBody') }]
      : []),
  ]
  return (
    <div className="flex flex-col">
      <Hero
        credit={schoolPhotoKey(theme)}
        title={t('home.staff.hello', { name: me.first_name })}
        lead={me.school?.name}
        actions={
          <>
            <button type="button" className={HERO_ACTION.main} onClick={() => setCreating(true)}>
              {t('teach.create.cta')}
            </button>
            <Link to="/content/courses" className={HERO_ACTION.second}>
              {t('dashboard.teacher.coursesCta')}
            </Link>
          </>
        }
        aside={
          <section
            aria-labelledby="actions-title"
            className="rise bg-surface text-fg flex max-w-[540px] flex-[1_1_420px] flex-col gap-2 rounded-[var(--radius-lg)] p-6 shadow-[0_30px_70px_-30px_rgb(8_20_26/0.55)]"
            style={{ animationDelay: '0.15s' }}
          >
            <h2 id="actions-title" className="font-display px-4 pt-1 pb-2 text-[1.625rem] font-semibold tracking-[-0.02em]">
              {t('dashboard.teacher.actions')}
            </h2>
            <ul className="flex flex-col gap-1">
              {actions.map(({ to, icon: Icon, label, body }) => (
                <li key={to}>
                  <Link to={to} className="hover:bg-soft group flex items-center gap-4 rounded-[18px] px-4 py-3.5 transition-colors">
                    <span className="bg-soft text-primary grid size-11 shrink-0 place-items-center rounded-[14px]">
                      <Icon aria-hidden="true" className="size-5" />
                    </span>
                    <span className="flex flex-col">
                      <strong className="font-semibold">{label}</strong>
                      <span className="text-muted text-[0.9375rem]">{body}</span>
                    </span>
                    <ArrowRight aria-hidden="true" className="text-muted ms-auto size-5 shrink-0 motion-safe:transition-transform motion-safe:group-hover:translate-x-1 rtl:-scale-x-100" />
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        }
      >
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
      <DashboardBody>
        <section aria-labelledby="classes-title" className="flex flex-col gap-4">
          <h2 id="classes-title" className="sr-only">
            {t('teach.home.classes')}
          </h2>
          {classes.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
          {classes.isPending ? <Skeleton className="h-48 rounded-[var(--radius-lg)]" /> : null}
          {classes.isSuccess && list.length === 0 ? (
            <Panel>
              <p className="text-muted">{t('teach.home.noClass')}</p>
              <Button className="mt-3 self-start" onClick={() => setCreating(true)}>
                {t('teach.create.cta')}
              </Button>
            </Panel>
          ) : null}
          {list.length ? (
            <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(340px,100%),1fr))] gap-6">
              {list.map((c, i) => {
                const a = activity.get(c.id)
                return (
                  <li key={c.id} className="flex">
                    <Panel as="div" delay={0.25 + i * 0.05} className="flex-1 gap-1">
                      <div className="flex items-baseline justify-between gap-3">
                        <h3 className="font-display text-[1.75rem] leading-tight font-semibold tracking-[-0.02em]">{c.name}</h3>
                        <span className="text-primary shrink-0 font-semibold">{languageName(c.language_code)}</span>
                      </div>
                      <p className="text-muted flex flex-wrap items-center gap-2">
                        <LevelBadge level={c.cefr_level} />
                        {t('teach.home.students', { count: c.students_count })}
                        {c.groups.length ? `, ${t('school.classes.groupsCount', { count: c.groups.length })}` : ''}
                      </p>
                      {a ? <p className="text-muted text-sm">{t('dashboard.teacher.activeShare', { active: a.active_students_7d, total: a.students })}</p> : null}
                      <span aria-hidden="true" className="min-h-4 flex-1" />
                      <div className="bg-soft mt-auto flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-[18px] px-4 py-3">
                        <Link to="/teach/students" search={{ class: c.id }} className="text-primary font-semibold underline-offset-4 hover:underline">
                          {t('dashboard.teacher.seeClass', { name: c.name })}
                        </Link>
                        {canInvite(me, c) ? (
                          <button
                            type="button"
                            onClick={() => setInviting(c)}
                            aria-label={t('teach.invite.of', { name: c.name })}
                            className="text-primary inline-flex items-center gap-1.5 font-semibold underline-offset-4 hover:underline"
                          >
                            <Link2 aria-hidden="true" className="size-4" /> {t('teach.invite.short')}
                          </button>
                        ) : null}
                        <Link
                          to="/teach/follow/$classId"
                          params={{ classId: c.id }}
                          aria-label={t('dashboard.teacher.followOf', { name: c.name })}
                          className="text-primary font-semibold underline-offset-4 hover:underline"
                        >
                          {t('follow.seeClass')}
                        </Link>
                      </div>
                    </Panel>
                  </li>
                )
              })}
            </ul>
          ) : null}
        </section>
        <FollowBlock space="teach">
          {(data) => (
            <div className="flex flex-wrap gap-6">
              <AlertsPanel space="teach" data={data} className="min-w-0 flex-[999_1_640px]" />
              <DifficultNotionsPanel data={data} className="flex-[1_1_340px]" />
            </div>
          )}
        </FollowBlock>
      </DashboardBody>
      {creating ? <CreateCourseDialog me={me} onClose={() => setCreating(false)} /> : null}
      {inviting ? <InviteDialog cls={inviting} onClose={() => setInviting(null)} /> : null}
    </div>
  )
}
