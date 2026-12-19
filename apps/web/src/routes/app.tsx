import { useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Outlet, redirect } from '@tanstack/react-router'
import { BookOpen, Languages, Layers, MessagesSquare, Sun, TrendingUp } from 'lucide-react'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { AppShell, type NavItem } from '@/components/layout/app-shell'
import { isOfflineSession, requireRole } from '@/features/auth/session'
import { purgeOtherUsers, setOfflineUser } from '@/lib/offline/db'
import { startAutoSync } from '@/lib/offline/sync'

export const Route = createFileRoute('/app')({
  beforeLoad: async ({ context, location }) => {
    const me = await requireRole(context.queryClient, ['student'])
    // Opened without a connection: only the offline space works (docs/OFFLINE_SYNC.md §7).
    if (isOfflineSession() && !location.pathname.startsWith('/app/offline')) throw redirect({ to: '/app/offline' })
    setOfflineUser(me.id)
    return { me }
  },
  component: AppLayout,
})

function AppLayout() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const queryClient = useQueryClient()
  useEffect(() => {
    const db = setOfflineUser(me.id)
    void purgeOtherUsers(me.id).catch(() => undefined)
    const stop = db ? startAutoSync(db) : () => undefined
    // Back online after an offline start: the real profile replaces the local one.
    const refresh = () => void queryClient.invalidateQueries({ queryKey: ['me'] })
    window.addEventListener('online', refresh)
    return () => {
      stop()
      window.removeEventListener('online', refresh)
    }
  }, [me.id, queryClient])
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
