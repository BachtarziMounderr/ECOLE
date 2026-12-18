import { createFileRoute, Outlet } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { AppShell } from '@/components/layout/app-shell'
import { requireRole } from '@/features/auth/session'
import { schoolNav } from '@/features/navigation'

export const Route = createFileRoute('/school')({
  beforeLoad: async ({ context }) => ({ me: await requireRole(context.queryClient, ['school_admin']) }),
  component: SchoolLayout,
})

function SchoolLayout() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const nav = schoolNav(t)
  return (
    <AppShell me={me} nav={nav} variant="staff">
      <Outlet />
    </AppShell>
  )
}
