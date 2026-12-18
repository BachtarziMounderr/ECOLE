import { createFileRoute, Outlet } from '@tanstack/react-router'
import { Building2, FileSpreadsheet, GraduationCap, House, LayoutGrid, Ticket, Users } from 'lucide-react'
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
    { label: t('nav.school.students'), icon: Users, to: '/school/students' },
    { label: t('nav.school.classes'), icon: LayoutGrid, to: '/school/classes' },
    { label: t('nav.school.teachers'), icon: GraduationCap, to: '/school/teachers' },
    { label: t('nav.school.invitations'), icon: Ticket, to: '/school/invitations' },
    { label: t('nav.school.imports'), icon: FileSpreadsheet, to: '/school/imports' },
    { label: t('nav.school.settings'), icon: Building2, to: '/school/settings' },
  ]
  return (
    <AppShell me={me} nav={nav} variant="staff">
      <Outlet />
    </AppShell>
  )
}
