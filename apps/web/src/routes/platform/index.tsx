import { useQuery } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { Figure, PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { formatNumber } from '@/lib/format'

export const Route = createFileRoute('/platform/')({ component: Dashboard })

function Dashboard() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const query = useQuery({
    queryKey: ['platform', 'dashboard'],
    queryFn: () => unwrap(api.GET('/api/v1/platform/dashboard')),
  })
  const d = query.data
  const n = (v: number | undefined) => (v === undefined ? '' : formatNumber(v))
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title={t('home.staff.hello', { name: me.first_name })} description={t('platform.dashboard.description')} />
      {query.isError ? (
        <Alert tone="error" title={t('common.loadError')}>
          <Button variant="link" onClick={() => void query.refetch()}>
            {t('common.retry')}
          </Button>
        </Alert>
      ) : null}
      {query.isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-busy="true">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
      ) : null}
      {d ? (
        <>
          <Section title={t('platform.dashboard.schools')}>
            <dl className="grid gap-4 sm:grid-cols-3">
              <Figure label={t('platform.dashboard.schoolsActive')} value={n(d.schools_active)} />
              <Figure label={t('platform.dashboard.schoolsSuspended')} value={n(d.schools_suspended)} />
              <Figure label={t('platform.dashboard.schoolsArchived')} value={n(d.schools_archived)} />
            </dl>
          </Section>
          <Section title={t('platform.dashboard.people')}>
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Figure label={t('platform.dashboard.schoolAdmins')} value={n(d.school_admins)} />
              <Figure label={t('platform.dashboard.teachers')} value={n(d.teachers)} />
              <Figure label={t('platform.dashboard.studentsInSchools')} value={n(d.students_in_schools)} />
              <Figure label={t('platform.dashboard.autonomous')} value={n(d.autonomous_learners)} />
            </dl>
          </Section>
          <Section title={t('platform.dashboard.activity')} description={t('platform.dashboard.aiPending')}>
            <dl className="grid gap-4 sm:grid-cols-2">
              <Figure label={t('platform.dashboard.active30')} value={n(d.students_active_30d)} />
              <Figure label={t('platform.dashboard.signups7')} value={n(d.signups_7d)} />
            </dl>
          </Section>
        </>
      ) : null}
    </div>
  )
}
