import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { FileSpreadsheet, LayoutGrid, Ticket, UserPlus } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Figure, PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'
import { FollowSummary, useFollowDashboard } from '@/features/follow/follow'
import { api, unwrap } from '@/lib/api'
import { formatNumber } from '@/lib/format'

export const Route = createFileRoute('/school/')({ component: Dashboard })

function Dashboard() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const data = useQuery({ queryKey: ['school', 'dashboard'], queryFn: () => unwrap(api.GET('/api/v1/school/dashboard')) })
  const school = useQuery({ queryKey: ['school', 'profile'], queryFn: () => unwrap(api.GET('/api/v1/school')) })
  const follow = useFollowDashboard('school')
  const d = data.data
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title={t('home.staff.hello', { name: me.first_name })} description={school.data?.name} />
      {data.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {data.isPending ? <Skeleton className="h-28" /> : null}
      {d ? (
        <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Figure
            label={t('school.dashboard.students')}
            value={formatNumber(d.students_active)}
            hint={d.students_pending_activation ? t('school.dashboard.pending', { count: d.students_pending_activation }) : undefined}
          />
          <Figure label={t('school.dashboard.classes')} value={formatNumber(d.classes)} />
          <Figure label={t('school.dashboard.teachers')} value={formatNumber(d.teachers)} />
          <Figure
            label={t('school.dashboard.codes')}
            value={formatNumber(d.active_codes)}
            hint={d.imports_to_confirm ? t('school.dashboard.imports', { count: d.imports_to_confirm }) : undefined}
          />
        </dl>
      ) : null}
      <Section title={t('school.dashboard.actions')}>
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Shortcut to="/school/students" icon={UserPlus} label={t('school.dashboard.addStudent')} body={t('school.dashboard.addStudentBody')} />
          <Shortcut to="/school/imports" icon={FileSpreadsheet} label={t('school.dashboard.import')} body={t('school.dashboard.importBody')} />
          <Shortcut to="/school/invitations" icon={Ticket} label={t('school.dashboard.code')} body={t('school.dashboard.codeBody')} />
          <Shortcut to="/school/classes" icon={LayoutGrid} label={t('school.dashboard.class')} body={t('school.dashboard.classBody')} />
        </ul>
      </Section>
      <Section
        title={t('follow.title')}
        description={t('follow.descriptionSchool')}
        actions={
          <Link to="/school/follow" className="text-primary text-sm font-medium underline-offset-4 hover:underline">
            {t('follow.open')}
          </Link>
        }
      >
        {follow.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
        {follow.isPending ? <Skeleton className="h-40" /> : null}
        {follow.data ? <FollowSummary space="school" data={follow.data} compact /> : null}
      </Section>
    </div>
  )
}

function Shortcut({ to, icon: Icon, label, body }: { to: string; icon: LucideIcon; label: string; body: string }) {
  return (
    <li>
      <Link
        to={to}
        className="border-line bg-surface hover:border-primary/60 flex h-full flex-col gap-2 rounded-[var(--radius-md)] border p-4 transition-colors"
      >
        <Icon aria-hidden="true" className="text-primary size-6" />
        <span className="font-medium">{label}</span>
        <span className="text-muted text-sm">{body}</span>
      </Link>
    </li>
  )
}
