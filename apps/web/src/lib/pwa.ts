import { Workbox } from 'workbox-window'
import { toast } from 'sonner'
import i18n from '@/lib/i18n'

let workbox: Workbox | null = null

/** The service worker registration (docs/OFFLINE_SYNC.md §3), production builds only. A new
 * version waits for the learner's go ("Recharger"), so a review in progress is never cut. */
export function registerServiceWorker(): void {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return
  workbox = new Workbox('/sw.js', { scope: '/' })
  workbox.addEventListener('waiting', () => {
    toast(i18n.t('pwa.updateTitle'), {
      description: i18n.t('pwa.updateBody'),
      duration: Infinity,
      action: {
        label: i18n.t('pwa.reload'),
        onClick: () => {
          workbox?.addEventListener('controlling', () => window.location.reload())
          workbox?.messageSkipWaiting()
        },
      },
    })
  })
  void workbox.register()
}

export async function serviceWorkerRegistration(): Promise<ServiceWorkerRegistration | undefined> {
  if (!('serviceWorker' in navigator)) return undefined
  return navigator.serviceWorker.getRegistration('/')
}
