import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowRight, FileSpreadsheet, LayoutGrid, Ticket, UserPlus } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'
import { AlertsPanel, ClassesPanel, FollowBlock } from '@/features/dashboard/follow-panels'
import { DashboardBody, Hero, HeroFigures, Panel, PanelTitle } from '@/features/dashboard/hero'
import { AppearanceEditor } from '@/features/school/appearance'
import { api, unwrap } from '@/lib/api'
import { formatNumber } from '@/lib/format'
import { schoolPhotoKey, themeFor } from '@/lib/school-theme'

export const Route = createFileRoute('/school/')({ component: Dashboard })

function Dashboard() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const theme = themeFor(me)
  const data = useQuery({ queryKey: ['school', 'dashboard'], queryFn: () => unwrap(api.GET('/api/v1/school/dashboard')) })
  const d = data.data
  const toDo = d
    ? [
        ...(d.students_pending_activation
          ? [{ to: '/school/students' as const, label: t('dashboard.school.pendingLink', { count: d.students_pending_activation }) }]
          : []),
        ...(d.imports_to_confirm ? [{ to: '/school/imports' as const, label: t('dashboard.school.importsLink', { count: d.imports_to_confirm }) }] : []),
      ]
    : []
  return (
    <div className="flex flex-col">
      <Hero
        credit={schoolPhotoKey(theme)}
        eyebrow={t('home.staff.hello', { name: me.first_name })}
        title={theme.name ?? me.school?.name ?? ''}
      >
        {d ? (
          <HeroFigures
            items={[
              { label: t('school.dashboard.students'), value: formatNumber(d.students_active) },
              { label: t('school.dashboard.teachers'), value: formatNumber(d.teachers) },
              { label: t('school.dashboard.classes'), value: formatNumber(d.classes) },
              { label: t('school.dashboard.codes'), value: formatNumber(d.active_codes) },
            ]}
          />
        ) : null}
      </Hero>
      <DashboardBody>
        {data.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
        {data.isPending ? <Skeleton className="h-40 rounded-[var(--radius-lg)]" /> : null}
        <div className="flex flex-wrap gap-6">
          <Panel aria-labelledby="todo-title" delay={0.15} className="min-w-0 flex-[1_1_340px]">
            <PanelTitle id="todo-title">{t('dashboard.school.toDo')}</PanelTitle>
            {d && toDo.length === 0 ? <p className="text-muted">{t('dashboard.school.toDoNone')}</p> : null}
            {toDo.length ? (
              <ul className="flex flex-col gap-2">
                {toDo.map((item) => (
                  <li key={item.to}>
                    <Link to={item.to} className="bg-soft group flex items-center justify-between gap-4 rounded-[18px] px-5 py-4 font-semibold">
                      {item.label}
                      <span className="bg-primary text-primary-fg inline-flex h-10 shrink-0 items-center gap-1.5 rounded-full px-4 text-sm">
                        {t('dashboard.school.open')}
                        <ArrowRight aria-hidden="true" className="size-4 motion-safe:transition-transform motion-safe:group-hover:translate-x-0.5 rtl:-scale-x-100" />
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : null}
          </Panel>
          <Panel aria-labelledby="shortcuts-title" delay={0.2} className="min-w-0 flex-[999_1_640px]">
            <PanelTitle id="shortcuts-title">{t('school.dashboard.actions')}</PanelTitle>
            <ul className="grid gap-3 sm:grid-cols-2">
              <Shortcut to="/school/students" icon={UserPlus} label={t('school.dashboard.addStudent')} body={t('school.dashboard.addStudentBody')} />
              <Shortcut to="/school/imports" icon={FileSpreadsheet} label={t('school.dashboard.import')} body={t('school.dashboard.importBody')} />
              <Shortcut to="/school/invitations" icon={Ticket} label={t('school.dashboard.code')} body={t('school.dashboard.codeBody')} />
              <Shortcut to="/school/classes" icon={LayoutGrid} label={t('school.dashboard.class')} body={t('school.dashboard.classBody')} />
            </ul>
          </Panel>
        </div>
        <FollowBlock space="school">
          {(follow) => (
            <div className="flex flex-col gap-6">
              <ClassesPanel space="school" data={follow} />
              <AlertsPanel space="school" data={follow} />
            </div>
          )}
        </FollowBlock>
        <AppearanceEditor />
      </DashboardBody>
    </div>
  )
}

function Shortcut({ to, icon: Icon, label, body }: { to: string; icon: LucideIcon; label: string; body: string }) {
  return (
    <li className="flex">
      <Link to={to} className="hover:bg-soft group flex flex-1 items-start gap-4 rounded-[18px] p-4 transition-colors">
        <span className="bg-soft text-primary grid size-11 shrink-0 place-items-center rounded-[14px]">
          <Icon aria-hidden="true" className="size-5" />
        </span>
        <span className="flex flex-col gap-0.5">
          <span className="font-semibold">{label}</span>
          <span className="text-muted text-sm">{body}</span>
        </span>
      </Link>
    </li>
  )
}
