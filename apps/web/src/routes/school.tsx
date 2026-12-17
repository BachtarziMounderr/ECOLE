import { createFileRoute, Outlet } from '@tanstack/react-router'
import { Building2, GraduationCap, House, LayoutGrid, Ticket, Users } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { AppShell, type NavItem } from '@/components/layout/app-shell'
import { requireRole } from '@/features/auth/session'

export const Route = createFileRoute('/school')({
  beforeLoad: async ({ context }) => ({ me: await requireRole(context.queryClient, ['school_admin']) }),
  component: SchoolLayout,
})

function SchoolLayout() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const nav: NavItem[] = [
    { label: t('nav.school.home'), icon: House, to: '/school' },
    { label: t('nav.school.teachers'), icon: GraduationCap },
    { label: t('nav.school.students'), icon: Users },
    { label: t('nav.school.classes'), icon: LayoutGrid },
    { label: t('nav.school.invitations'), icon: Ticket },
    { label: t('nav.school.settings'), icon: Building2 },
  ]
  return (
    <AppShell me={me} nav={nav} variant="staff">
      <Outlet />
    </AppShell>
  )
}
