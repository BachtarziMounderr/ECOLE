/**
 * Synchronisation (docs/OFFLINE_SYNC.md §6): the outbox is sent in batches of 500 when the
 * connection comes back, when the app regains focus and every 5 minutes; then the notion states
 * changed elsewhere are pulled. Accepted and duplicate events leave the queue; rejected ones stay
 * visible with their reason. A network failure leaves everything pending for the next attempt.
 */
import { api, ApiError, unwrap } from '@/lib/api'
import { deviceId, getMeta, setMeta, type LinguaDb, type OutboxEvent } from './db'

export const BATCH = 500
const INTERVAL_MS = 5 * 60_000
const SYNCED_KEPT_MS = 7 * 24 * 3600_000
const REJECTED_KEPT_MS = 30 * 24 * 3600_000

export interface SyncReport {
  sent: number
  rejected: number
}

let running: Promise<SyncReport> | null = null

export function chunks<T>(items: T[], size: number): T[][] {
  const out: T[][] = []
  for (let i = 0; i < items.length; i += size) out.push(items.slice(i, i + size))
  return out
}

function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError || (error instanceof ApiError && error.status >= 500)
}

/** Sends the pending events; one run at a time (a second call waits for the first). */
export function flush(db: LinguaDb): Promise<SyncReport> {
  running ??= doFlush(db).finally(() => {
    running = null
  })
  return running
}

async function doFlush(db: LinguaDb): Promise<SyncReport> {
  const report: SyncReport = { sent: 0, rejected: 0 }
  if (!navigator.onLine) return report
  const pending = await db.outbox.where('status').equals('pending').sortBy('createdAt')
  const device = await deviceId(db)
  for (const batch of chunks(pending, BATCH)) {
    const before = Date.now()
    let out
    try {
      out = await unwrap(
        api.POST('/api/v1/sync', {
          body: {
            device_id: device,
            events: batch.map((e) => ({
              client_event_id: e.id,
              type: e.type,
              occurred_at: e.occurredAt,
              payload: e.payload,
            })),
          },
        }),
      )
    } catch (error) {
      if (isNetworkError(error)) return report
      throw error
    }
    const after = Date.now()
    const offset = Date.parse(out.server_time) - (before + after) / 2
    if (Number.isFinite(offset)) await setMeta(db, 'clockOffsetMs', Math.round(offset))
    const byId = new Map(batch.map((e) => [e.id, e]))
    const now = new Date().toISOString()
    await db.transaction('rw', db.outbox, async () => {
      for (const result of out.results) {
        const event = byId.get(result.client_event_id)
        if (!event) continue
        if (result.status === 'rejected') {
          report.rejected += 1
          await db.outbox.update(event.id, { status: 'rejected', errorCode: result.error_code ?? 'rejected' })
        } else if (event.type === 'exercise_answer') {
          report.sent += 1
          // Kept a few days so the learner sees the server's correction of an offline answer.
          await db.outbox.update(event.id, { status: 'synced', verdict: result.verdict ?? undefined, syncedAt: now })
        } else {
          report.sent += 1
          await db.outbox.delete(event.id)
        }
      }
    })
  }
  await setMeta(db, 'lastSyncAt', new Date().toISOString())
  await pullChanges(db)
  await purge(db)
  return report
}

/** Notion states changed elsewhere (another device, a lesson online, a conversation). */
export async function pullChanges(db: LinguaDb): Promise<void> {
  let since = Number((await getMeta(db, 'syncCursor')) ?? 0)
  for (let page = 0; page < 20; page += 1) {
    let out
    try {
      out = await unwrap(api.GET('/api/v1/sync/changes', { params: { query: { since } } }))
    } catch (error) {
      if (isNetworkError(error)) return
      throw error
    }
    if (out.notions.length) {
      const changed = new Map(out.notions.map((n) => [n.learner_notion_id, n]))
      await db.transaction('rw', db.packages, db.done, async () => {
        for (const stored of await db.packages.toArray()) {
          let touched = false
          const cards = stored.data.cards.map((card) => {
            const change = changed.get(card.learner_notion_id)
            if (!change) return card
            touched = true
            return { ...card, status: change.status, due_at: change.due_at ?? null, is_new: change.status === 'new' }
          })
          if (touched) await db.packages.put({ ...stored, data: { ...stored.data, cards } })
        }
        // A card reviewed offline is back in the local queue once its new due date is known.
        await db.done.where('cardId').anyOf([...changed.keys()]).delete()
      })
    }
    since = out.next_cursor
    await setMeta(db, 'syncCursor', since)
    if (!out.has_more) return
  }
}

async function purge(db: LinguaDb): Promise<void> {
  const now = Date.now()
  const old = (await db.outbox.toArray()).filter(
    (e: OutboxEvent) =>
      (e.status === 'synced' && now - Date.parse(e.syncedAt ?? e.createdAt) > SYNCED_KEPT_MS) ||
      (e.status === 'rejected' && now - Date.parse(e.createdAt) > REJECTED_KEPT_MS),
  )
  await db.outbox.bulkDelete(old.map((e) => e.id))
}

/** Downloads (or refreshes) the package of one language. */
export async function downloadPackage(db: LinguaDb, language: string, name: string): Promise<void> {
  const data = await unwrap(api.GET('/api/v1/memory/{lang}/offline-package', { params: { path: { lang: language } } }))
  await db.transaction('rw', db.packages, db.done, db.meta, async () => {
    await db.packages.put({ language, name, data, savedAt: new Date().toISOString() })
    await db.done.where('language').equals(language).delete()
    const cursor = Number((await getMeta(db, 'syncCursor')) ?? 0)
    if (data.state_cursor > cursor) await setMeta(db, 'syncCursor', data.state_cursor)
  })
  // Asks the browser not to evict the package under storage pressure (§3).
  void navigator.storage?.persist?.()
}

/** Background triggers: reconnection, focus, every 5 minutes. Returns the cleanup. */
export function startAutoSync(db: LinguaDb): () => void {
  const run = () => {
    void flush(db).catch(() => undefined)
  }
  const onVisible = () => {
    if (document.visibilityState === 'visible') run()
  }
  window.addEventListener('online', run)
  document.addEventListener('visibilitychange', onVisible)
  const timer = window.setInterval(run, INTERVAL_MS)
  run()
  return () => {
    window.removeEventListener('online', run)
    document.removeEventListener('visibilitychange', onVisible)
    window.clearInterval(timer)
  }
}
