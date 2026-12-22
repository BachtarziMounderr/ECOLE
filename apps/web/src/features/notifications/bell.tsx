import { Link } from '@tanstack/react-router'
import { Bell } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { buttonVariants } from '@/components/ui/button'
import type { Role } from '@/features/auth/session'
import { cn } from '@/lib/cn'
import { NOTIFICATIONS_PATH, useUnreadCount } from './notifications'

export function NotificationBell({ role, enabled = true, className }: { role: Role; enabled?: boolean; className?: string }) {
  const { t } = useTranslation()
  const unread = useUnreadCount(enabled).data?.unread ?? 0
  const label = unread ? t('notifications.bellUnread', { count: unread }) : t('notifications.title')
  if (!enabled) {
    // Offline: the centre lives on the server.
    return (
      <span aria-disabled="true" title={t('offline.needsConnection')} className={cn(buttonVariants({ variant: 'ghost', size: 'icon' }), 'text-muted/70 cursor-not-allowed', className, 'opacity-60')}>
        <Bell aria-hidden="true" />
        <span className="sr-only">
          {t('notifications.title')} — {t('offline.needsConnection')}
        </span>
      </span>
    )
  }
  return (
    <Link to={NOTIFICATIONS_PATH[role]} aria-label={label} title={label} className={cn(buttonVariants({ variant: 'ghost', size: 'icon' }), 'relative', className)}>
      <Bell aria-hidden="true" />
      {unread ? (
        <span aria-hidden="true" className="bg-danger absolute end-1 top-1 grid min-w-4 place-items-center rounded-full px-1 text-[0.65rem] leading-4 font-semibold text-white tabular-nums">
          {unread > 9 ? '9+' : unread}
        </span>
      ) : null}
    </Link>
  )
}
