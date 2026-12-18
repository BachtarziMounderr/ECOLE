import { createFileRoute, Outlet } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { AppShell } from '@/components/layout/app-shell'
import { requireRole } from '@/features/auth/session'
import { platformNav } from '@/features/navigation'

export const Route = createFileRoute('/platform')({
  beforeLoad: async ({ context }) => ({ me: await requireRole(context.queryClient, ['super_admin']) }),
  component: PlatformLayout,
})

function PlatformLayout() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const nav = platformNav(t)
  return (
    <AppShell me={me} nav={nav} variant="staff">
      <Outlet />
    </AppShell>
  )
}
