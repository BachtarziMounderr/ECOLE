/// <reference lib="webworker" />
// Service worker (docs/OFFLINE_SYNC.md §3, §9): precached app shell so the app opens offline,
// SPA navigations served from the shell, the API never cached (offline data lives in IndexedDB
// under application control), Web Push notifications and their click.
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from 'workbox-precaching'
import { NavigationRoute, registerRoute } from 'workbox-routing'

declare const self: ServiceWorkerGlobalScope & { __WB_MANIFEST: (string | { url: string; revision: string | null })[] }

cleanupOutdatedCaches()
precacheAndRoute(self.__WB_MANIFEST)
registerRoute(new NavigationRoute(createHandlerBoundToURL('/index.html'), { denylist: [/^\/api\//] }))

// A new version waits until the learner chooses "Recharger" (no surprise reload mid-review).
self.addEventListener('message', (event) => {
  if (event.data && (event.data as { type?: string }).type === 'SKIP_WAITING') void self.skipWaiting()
})

interface PushPayload {
  title?: string
  body?: string
  url?: string
  tag?: string
}

/** Only same-origin paths are opened from a notification. */
function safePath(url: unknown): string {
  if (typeof url !== 'string') return '/app'
  try {
    // Resolved like the browser would ("/\host" means "//host"): only this origin is kept.
    const target = new URL(url, self.location.origin)
    return target.origin === self.location.origin ? target.pathname + target.search : '/app'
  } catch {
    return '/app'
  }
}

self.addEventListener('push', (event) => {
  let data: PushPayload
  try {
    data = (event.data?.json() ?? {}) as PushPayload
  } catch {
    data = { body: event.data?.text() }
  }
  event.waitUntil(
    self.registration.showNotification(data.title ?? 'Lingua AI', {
      body: data.body ?? '',
      tag: data.tag,
      icon: '/icons/icon-192.png',
      badge: '/icons/icon-192.png',
      data: { url: safePath(data.url) },
    }),
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const target = safePath((event.notification.data as { url?: string } | null)?.url)
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
      for (const client of windows) {
        if (new URL(client.url).origin === self.location.origin) {
          await client.focus()
          await (client as WindowClient).navigate(target)
          return
        }
      }
      await self.clients.openWindow(target)
    })(),
  )
})
