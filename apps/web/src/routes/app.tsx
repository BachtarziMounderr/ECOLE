import { createFileRoute, Outlet } from '@tanstack/react-router'
import { BookOpen, Languages, Layers, MessagesSquare, Sun, TrendingUp } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { AppShell, type NavItem } from '@/components/layout/app-shell'
import { requireRole } from '@/features/auth/session'

export const Route = createFileRoute('/app')({
  beforeLoad: async ({ context }) => ({ me: await requireRole(context.queryClient, ['student']) }),
  component: AppLayout,
})

function AppLayout() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const nav: NavItem[] = [
    { label: t('nav.student.today'), icon: Sun, to: '/app' },
    { label: t('nav.student.learn'), icon: BookOpen, to: '/app/learn' },
    { label: t('nav.student.speak'), icon: MessagesSquare, to: '/app/speak' },
    { label: t('nav.student.review'), icon: Layers, to: '/app/review' },
    { label: t('nav.student.progress'), icon: TrendingUp, to: '/app/progress' },
    { label: t('nav.student.languages'), icon: Languages, to: '/app/languages' },
  ]
  return (
    <AppShell me={me} nav={nav} variant="student">
      <Outlet />
    </AppShell>
  )
}
