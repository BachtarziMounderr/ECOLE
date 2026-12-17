import { createFileRoute, Outlet } from '@tanstack/react-router'
import { Building2, House, Languages, Library, ScrollText, SlidersHorizontal, Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { AppShell, type NavItem } from '@/components/layout/app-shell'
import { requireRole } from '@/features/auth/session'

export const Route = createFileRoute('/platform')({
  beforeLoad: async ({ context }) => ({ me: await requireRole(context.queryClient, ['super_admin']) }),
  component: PlatformLayout,
})

function PlatformLayout() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const nav: NavItem[] = [
    { label: t('nav.platform.home'), icon: House, to: '/platform' },
    { label: t('nav.platform.schools'), icon: Building2, to: '/platform/schools' },
    { label: t('nav.platform.library'), icon: Library },
    { label: t('nav.platform.settings'), icon: SlidersHorizontal, to: '/platform/settings' },
    { label: t('nav.platform.languages'), icon: Languages, to: '/platform/languages' },
    { label: t('nav.platform.ai'), icon: Sparkles },
    { label: t('nav.platform.audit'), icon: ScrollText, to: '/platform/audit' },
  ]
  return (
    <AppShell me={me} nav={nav} variant="staff">
      <Outlet />
    </AppShell>
  )
}
