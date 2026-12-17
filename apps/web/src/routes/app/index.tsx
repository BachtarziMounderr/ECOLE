import { createFileRoute } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { EmptySpace } from '@/components/layout/app-shell'

export const Route = createFileRoute('/app/')({ component: Home })

function Home() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  return (
    <div className="flex flex-col gap-6">
      <h1 className="font-display text-3xl font-semibold tracking-tight">
        {t('home.student.hello', { name: me.first_name })}
      </h1>
      <p className="text-muted">
        {me.memberships.length
          ? t('home.student.schools', { count: me.memberships.length, list: me.memberships.map((m) => m.school_name).join(', ') })
          : t('home.student.autonomous')}
      </p>
      <EmptySpace title={t('home.student.emptyTitle')} body={t('home.student.emptyBody')} />
    </div>
  )
}
