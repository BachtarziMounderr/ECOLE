import { createFileRoute } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { EmptySpace } from '@/components/layout/app-shell'

export const Route = createFileRoute('/platform/')({ component: Home })

function Home() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  return (
    <div className="flex flex-col gap-6">
      <h1 className="font-display text-3xl font-semibold tracking-tight">
        {t('home.staff.hello', { name: me.first_name })}
      </h1>
      <EmptySpace title={t('home.staff.emptyTitle')} body={t('home.staff.emptyBody')} />
    </div>
  )
}
