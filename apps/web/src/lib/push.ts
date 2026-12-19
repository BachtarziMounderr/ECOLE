/**
 * Web Push on this device (docs/OFFLINE_SYNC.md §9): asked only on a user gesture, never on the
 * first screen. iOS delivers pushes only to the app installed on the home screen (16.4+).
 */
import { api, unwrap } from '@/lib/api'
import { serviceWorkerRegistration } from '@/lib/pwa'

export type PushState = 'unsupported' | 'needs-install' | 'denied' | 'off' | 'on'

export function isIos(): boolean {
  return /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
}

export function isStandalone(): boolean {
  return window.matchMedia('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true
}

function supported(): boolean {
  return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
}

export async function currentSubscription(): Promise<PushSubscription | null> {
  if (!supported()) return null
  const registration = await serviceWorkerRegistration()
  return (await registration?.pushManager.getSubscription()) ?? null
}

export async function pushState(): Promise<PushState> {
  if (!supported()) return isIos() && !isStandalone() ? 'needs-install' : 'unsupported'
  if (!(await serviceWorkerRegistration())) return 'unsupported'
  if (Notification.permission === 'denied') return 'denied'
  return (await currentSubscription()) ? 'on' : 'off'
}

function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const padded = base64url.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (base64url.length % 4)) % 4)
  const raw = atob(padded)
  const bytes = new Uint8Array(new ArrayBuffer(raw.length))
  for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i)
  return bytes
}

/** Returns the resulting state; 'unsupported' also covers a server without push keys. */
export async function enablePush(): Promise<PushState> {
  const registration = await serviceWorkerRegistration()
  if (!supported() || !registration) return 'unsupported'
  const { public_key } = await unwrap(api.GET('/api/v1/notifications/vapid-public-key'))
  if (!public_key) return 'unsupported'
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') return permission === 'denied' ? 'denied' : 'off'
  const subscription =
    (await registration.pushManager.getSubscription()) ??
    (await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(public_key) }))
  const json = subscription.toJSON()
  await unwrap(
    api.POST('/api/v1/notifications/push-subscriptions', {
      body: {
        endpoint: subscription.endpoint,
        keys: { p256dh: json.keys?.p256dh ?? '', auth: json.keys?.auth ?? '' },
        user_agent: navigator.userAgent.slice(0, 300),
      },
    }),
  )
  return 'on'
}

/** This device stops receiving pushes (also called at logout). Never throws. */
export async function disablePush(): Promise<void> {
  try {
    const subscription = await currentSubscription()
    if (!subscription) return
    // The browser first, so that it stops even offline (shared computer): the push service then
    // answers 404/410 and the server drops the endpoint on its own.
    const endpoint = subscription.endpoint
    await subscription.unsubscribe().catch(() => false)
    await api.POST('/api/v1/notifications/push-subscriptions/remove', { body: { endpoint } })
  } catch {
    // offline or already gone
  }
}
