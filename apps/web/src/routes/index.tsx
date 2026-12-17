import { createFileRoute } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { ServiceStatus } from '@/features/health/ServiceStatus'

export const Route = createFileRoute('/')({ component: Home })

function Home() {
  const { t } = useTranslation()
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center gap-4 p-6">
      <h1 className="text-3xl font-semibold">{t('app.name')}</h1>
      <p>{t('app.tagline')}</p>
      <ServiceStatus />
    </main>
  )
}
