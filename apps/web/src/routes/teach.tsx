import { createFileRoute, Outlet } from '@tanstack/react-router'
import { ChartLine, FileSpreadsheet, FileText, House, ListChecks, Ticket, Users } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { AppShell, type NavItem } from '@/components/layout/app-shell'
import { requireRole } from '@/features/auth/session'
import { can } from '@/features/school/shared'

export const Route = createFileRoute('/teach')({
  beforeLoad: async ({ context }) => ({ me: await requireRole(context.queryClient, ['teacher']) }),
  component: TeachLayout,
})

function TeachLayout() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const nav: NavItem[] = [
    { label: t('nav.teacher.home'), icon: House, to: '/teach' },
    { label: t('nav.teacher.students'), icon: Users, to: '/teach/students' },
    // Delegated permissions (§11, §23): absent = entry hidden, the action is not theirs.
    ...(can(me, 'students.invite') ? [{ label: t('nav.teacher.invitations'), icon: Ticket, to: '/teach/invitations' }] : []),
    ...(can(me, 'students.import_csv') ? [{ label: t('nav.teacher.imports'), icon: FileSpreadsheet, to: '/teach/imports' }] : []),
    { label: t('nav.teacher.courses'), icon: FileText },
    { label: t('nav.teacher.exercises'), icon: ListChecks },
    { label: t('nav.teacher.tracking'), icon: ChartLine },
  ]
  return (
    <AppShell me={me} nav={nav} variant="staff">
      <Outlet />
    </AppShell>
  )
}
