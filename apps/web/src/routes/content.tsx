import { createFileRoute, Outlet } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { AppShell } from '@/components/layout/app-shell'
import { requireRole } from '@/features/auth/session'
import { authorNav } from '@/features/navigation'

/** Authoring (§9–§12): teachers, school admins and the super-admin share these pages, each in
 * their own space's navigation. What they may see and change is decided by the API. */
export const Route = createFileRoute('/content')({
  beforeLoad: async ({ context }) => ({
    me: await requireRole(context.queryClient, ['teacher', 'school_admin', 'super_admin']),
  }),
  component: ContentLayout,
})

function ContentLayout() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  return (
    <AppShell me={me} nav={authorNav(me, t)} variant="staff">
      <Outlet />
    </AppShell>
  )
}
