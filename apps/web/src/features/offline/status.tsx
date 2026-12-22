import { Link } from '@tanstack/react-router'
import { CloudDownload, CloudOff, RefreshCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { cn } from '@/lib/cn'
import { useOnline, usePendingCount } from '@/lib/offline/hooks'

/** Header chip (OFFLINE_SYNC §1): online, offline, or results waiting to be synchronised. Always
 * a way into the offline page. */
/** `onAccent`: inside the school-coloured header band. */
export function OfflineStatus({ onAccent = false }: { onAccent?: boolean }) {
  const { t } = useTranslation()
  const online = useOnline()
  const pending = usePendingCount()
  const label = !online
    ? pending
      ? t('offline.statusOfflinePending', { count: pending })
      : t('offline.statusOffline')
    : pending
      ? t('offline.statusPending', { count: pending })
      : t('offline.statusOnline')
  const Icon = !online ? CloudOff : pending ? RefreshCw : CloudDownload
  return (
    <>
    <Link
      to="/app/offline"
      title={t('offline.title')}
      className={cn(
        'inline-flex min-h-11 items-center gap-2 rounded-full border px-3 text-sm font-medium',
        onAccent
          ? !online
            ? 'border-highlight bg-highlight text-highlight-fg'
            : pending
              ? 'border-white bg-white text-[rgb(18_25_29)]'
              : 'border-transparent text-white hover:bg-white/15'
          : !online
            ? 'border-warning/60 bg-warning/15'
            : pending
              ? 'border-primary/40 bg-primary/10'
              : 'border-line text-muted hover:bg-sunken',
      )}
    >
      <Icon aria-hidden="true" className="size-4" />
      <span className={cn(online && !pending && 'sr-only sm:not-sr-only')}>{label}</span>
    </Link>
    <span role="status" className="sr-only">
      {!online || pending ? label : ''}
    </span>
    </>
  )
}
