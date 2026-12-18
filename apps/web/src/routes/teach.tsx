import { createFileRoute, Outlet } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { AppShell } from '@/components/layout/app-shell'
import { requireRole } from '@/features/auth/session'
import { teacherNav } from '@/features/navigation'

export const Route = createFileRoute('/teach')({
  beforeLoad: async ({ context }) => ({ me: await requireRole(context.queryClient, ['teacher']) }),
  component: TeachLayout,
})

function TeachLayout() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const nav = teacherNav(me, t)
  return (
    <AppShell me={me} nav={nav} variant="staff">
      <Outlet />
    </AppShell>
  )
}
