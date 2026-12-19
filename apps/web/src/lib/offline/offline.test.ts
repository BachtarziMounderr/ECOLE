import 'fake-indexeddb/auto'
import Dexie from 'dexie'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Card } from '@/features/memory/memory'
import { offlineQueue } from '@/features/offline/offline'
import { dbName, deleteOfflineData, enqueue, getMeta, purgeOtherUsers, setMeta, setOfflineUser, type OfflinePackage } from './db'
import { chunks, flush } from './sync'

const card = (id: string, extra: Partial<Card>): Card => ({
  learner_notion_id: id,
  language_code: 'en',
  kind: 'vocabulary',
  front: id,
  back: '',
  explanation: null,
  examples: [],
  status: 'review',
  due_at: null,
  interval_days: 1,
  is_new: false,
  personal: false,
  sources: [],
  ...extra,
})

function pkg(cards: Card[], newLimit = 1): OfflinePackage {
  return {
    package_version: 1,
    language_code: 'en',
    generated_at: new Date().toISOString(),
    expires_at: new Date(Date.now() + 7 * 864e5).toISOString(),
    state_cursor: 10,
    daily_new_limit: newLimit,
    cards,
    lessons: [],
  }
}

function respond(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
}

describe('offline store', () => {
  beforeEach(() => {
    vi.stubGlobal('navigator', { ...navigator, onLine: true })
  })
  afterEach(async () => {
    vi.unstubAllGlobals()
    setOfflineUser(null)
    for (const name of await Dexie.getDatabaseNames()) await Dexie.delete(name)
  })

  it('keeps one database per user and deletes it at logout', async () => {
    const amel = setOfflineUser('amel')
    if (!amel) throw new Error('no db')
    await enqueue(amel, { type: 'review', payload: { x: 1 }, language: 'en', label: 'go' })
    const yanis = setOfflineUser('yanis')
    if (!yanis) throw new Error('no db')
    expect(await yanis.outbox.count()).toBe(0)
    expect(await Dexie.getDatabaseNames()).toEqual(expect.arrayContaining([dbName('amel'), dbName('yanis')]))
    await deleteOfflineData('amel')
    expect(await Dexie.getDatabaseNames()).not.toContain(dbName('amel'))
  })

  it('deletes the leftovers of other accounts at sign-in, unless results are still unsent', async () => {
    const amel = setOfflineUser('amel')
    if (!amel) throw new Error('no db')
    await enqueue(amel, { type: 'review', payload: {}, language: 'en', label: 'go' })
    const yanis = setOfflineUser('yanis')
    if (!yanis) throw new Error('no db')
    await setMeta(yanis, 'deviceId', 'x')
    const ines = setOfflineUser('ines')
    if (!ines) throw new Error('no db')
    await setMeta(ines, 'deviceId', 'y')
    await purgeOtherUsers('ines')
    const names = await Dexie.getDatabaseNames()
    expect(names).toContain(dbName('amel'))
    expect(names).not.toContain(dbName('yanis'))
    expect(names).toContain(dbName('ines'))
  })

  it('stamps events with the device clock corrected by the server offset', async () => {
    const db = setOfflineUser('amel')
    if (!db) throw new Error('no db')
    await setMeta(db, 'clockOffsetMs', 60_000)
    const before = Date.now()
    const event = await enqueue(db, { type: 'review', payload: {}, language: 'en', label: 'go' })
    expect(Date.parse(event.occurredAt) - before).toBeGreaterThanOrEqual(59_000)
    expect(event.status).toBe('pending')
  })

  it('builds the local queue: due cards first, new ones within the daily limit, done ones out', () => {
    const now = new Date()
    const data = pkg(
      [
        card('later', { due_at: new Date(now.getTime() + 3 * 864e5).toISOString() }),
        card('due2', { due_at: new Date(now.getTime() - 3600_000).toISOString() }),
        card('due1', { due_at: new Date(now.getTime() - 7200_000).toISOString() }),
        card('new1', { is_new: true, status: 'new' }),
        card('new2', { is_new: true, status: 'new' }),
        card('done', { due_at: new Date(now.getTime() - 60_000).toISOString() }),
      ],
      1,
    )
    const queue = offlineQueue(data, [{ language: 'en', cardId: 'done', doneAt: now.toISOString() }], now)
    expect(queue.map((c) => c.learner_notion_id)).toEqual(['due1', 'due2', 'new1'])
  })

  it('splits the outbox in batches of 500', () => {
    expect(chunks(Array.from({ length: 1201 }, (_, i) => i), 500).map((c) => c.length)).toEqual([500, 500, 201])
  })

  it('sends pending events, keeps rejected ones, then pulls changed states', async () => {
    const db = setOfflineUser('amel')
    if (!db) throw new Error('no db')
    await db.packages.put({ language: 'en', name: 'Anglais', savedAt: new Date().toISOString(), data: pkg([card('n1', { due_at: null })]) })
    await db.done.put({ language: 'en', cardId: 'n1', doneAt: new Date().toISOString() })
    const ok = await enqueue(db, { type: 'review', payload: { learner_notion_id: 'n1' }, language: 'en', label: 'n1' })
    const bad = await enqueue(db, { type: 'exercise_answer', payload: {}, language: 'en', label: 'free text' })
    const graded = await enqueue(db, { type: 'exercise_answer', payload: {}, language: 'en', label: 'fill', exerciseType: 'fill_blank' })
    const fetchMock = vi.fn(async (request: Request) => {
      if (request.url.endsWith('/api/v1/sync')) {
        return respond({
          server_time: new Date().toISOString(),
          results: [
            { client_event_id: ok.id, status: 'accepted' },
            { client_event_id: bad.id, status: 'rejected', error_code: 'needs_connection' },
            { client_event_id: graded.id, status: 'accepted', verdict: { is_correct: false, score: 0, expected: { answers: ['went'] }, explanation: null } },
          ],
        })
      }
      return respond({
        server_time: new Date().toISOString(),
        notions: [{ learner_notion_id: 'n1', language_code: 'en', status: 'review', due_at: '2030-01-01T00:00:00Z', suspended: false, state_version: 42 }],
        next_cursor: 42,
        has_more: false,
      })
    })
    vi.stubGlobal('fetch', fetchMock)

    const report = await flush(db)
    expect(report).toEqual({ sent: 2, rejected: 1 })
    expect(await db.outbox.get(ok.id)).toBeUndefined()
    expect((await db.outbox.get(bad.id))?.errorCode).toBe('needs_connection')
    expect((await db.outbox.get(graded.id))?.verdict?.expected).toEqual({ answers: ['went'] })
    expect(await getMeta(db, 'syncCursor')).toBe(42)
    expect((await db.packages.get('en'))?.data.cards[0]?.due_at).toBe('2030-01-01T00:00:00Z')
    expect(await db.done.count()).toBe(0)
    const sent = (await (fetchMock.mock.calls[0]?.[0] as Request).json()) as { events: { client_event_id: string }[] }
    expect(sent.events.map((e) => e.client_event_id)).toEqual([ok.id, bad.id, graded.id])
  })

  it('leaves everything pending when the network fails', async () => {
    const db = setOfflineUser('amel')
    if (!db) throw new Error('no db')
    await enqueue(db, { type: 'review', payload: {}, language: 'en', label: 'go' })
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch')
      }),
    )
    expect(await flush(db)).toEqual({ sent: 0, rejected: 0 })
    expect(await db.outbox.where('status').equals('pending').count()).toBe(1)
  })
})
