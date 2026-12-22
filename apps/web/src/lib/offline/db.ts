/**
 * Local store of the offline mode (docs/OFFLINE_SYNC.md §4): one IndexedDB database per user
 * (`lingua-<userId>`), so two accounts on one browser never see or send each other's data, and
 * logging out deletes everything at once. The server stays the authority: this store only keeps
 * the downloaded package and the events waiting to be sent.
 */
import Dexie, { type Table } from 'dexie'
import type { components } from '@lingua/api-client'

export type OfflinePackage = components['schemas']['OfflinePackage']
export type OfflineLesson = components['schemas']['OfflineLesson']
export type OfflineExercise = components['schemas']['OfflineExercise']
export type Verdict = components['schemas']['Verdict']

export type OutboxStatus = 'pending' | 'rejected' | 'synced'

export interface OutboxEvent {
  id: string // client UUID: the idempotency key on the server
  type: 'review' | 'exercise_answer'
  occurredAt: string
  payload: Record<string, unknown>
  status: OutboxStatus
  createdAt: string
  language: string
  label: string // what the learner recognises: the card front or the exercise's lesson
  exerciseType?: string // to show the server's correction of an offline answer
  errorCode?: string
  verdict?: Verdict
  syncedAt?: string
}

export interface StoredPackage {
  language: string
  name: string // language name to show offline
  data: OfflinePackage
  savedAt: string
}

export interface DoneCard {
  language: string
  cardId: string
  doneAt: string
}

export interface Meta {
  key: string
  value: string | number
}

export class LinguaDb extends Dexie {
  meta!: Table<Meta, string>
  packages!: Table<StoredPackage, string>
  outbox!: Table<OutboxEvent, string>
  done!: Table<DoneCard, [string, string]>

  constructor(userId: string) {
    super(dbName(userId))
    this.version(1).stores({
      meta: 'key',
      packages: 'language',
      outbox: 'id, status, createdAt',
      done: '[language+cardId], language, cardId',
    })
  }
}

export function dbName(userId: string): string {
  return `lingua-${userId}`
}

let current: { userId: string; db: LinguaDb } | null = null

/** The signed-in learner's database (opened lazily); null for staff or signed-out users. */
export function offlineDb(): LinguaDb | null {
  return current?.db ?? null
}

export function setOfflineUser(userId: string | null): LinguaDb | null {
  if (current?.userId === userId) return current.db
  current?.db.close()
  current = userId ? { userId, db: new LinguaDb(userId) } : null
  return current?.db ?? null
}

/** Logout: the local data of this user goes (package, queue, local session marker). */
export async function deleteOfflineData(userId: string): Promise<void> {
  if (current?.userId === userId) {
    current.db.close()
    current = null
  }
  await Dexie.delete(dbName(userId))
}

/**
 * At sign-in: another account's leftovers on this browser (closed without logging out, session
 * expired) are deleted. A database still holding unsent results is kept, so its owner's work is
 * not lost: it is sent at their next sign-in, and their logout deletes it.
 */
export async function purgeOtherUsers(userId: string): Promise<void> {
  const keep = dbName(userId)
  for (const name of await Dexie.getDatabaseNames()) {
    if (!name.startsWith('lingua-') || name === keep) continue
    const other = new Dexie(name)
    try {
      await other.open()
      const pending = other.tables.some((t) => t.name === 'outbox')
        ? await other.table('outbox').where('status').equals('pending').count()
        : 0
      other.close()
      if (pending === 0) await Dexie.delete(name)
    } catch {
      other.close()
    }
  }
}

export async function getMeta(db: LinguaDb, key: string): Promise<string | number | undefined> {
  return (await db.meta.get(key))?.value
}

export async function setMeta(db: LinguaDb, key: string, value: string | number): Promise<void> {
  await db.meta.put({ key, value })
}

export async function deviceId(db: LinguaDb): Promise<string> {
  const known = await getMeta(db, 'deviceId')
  if (typeof known === 'string') return known
  const id = crypto.randomUUID()
  await setMeta(db, 'deviceId', id)
  return id
}

/** Device time corrected by the last measured offset to the server clock (§6.3). */
export async function correctedNow(db: LinguaDb): Promise<string> {
  const offset = await getMeta(db, 'clockOffsetMs')
  return new Date(Date.now() + (typeof offset === 'number' ? offset : 0)).toISOString()
}

/** Last createdAt handed out: events of the same millisecond keep the order they were made in. */
let lastCreatedMs = 0

function nextCreatedAt(): string {
  lastCreatedMs = Math.max(Date.now(), lastCreatedMs + 1)
  return new Date(lastCreatedMs).toISOString()
}

export async function enqueue(
  db: LinguaDb,
  event: Pick<OutboxEvent, 'type' | 'payload' | 'language' | 'label' | 'exerciseType'>,
): Promise<OutboxEvent> {
  const row: OutboxEvent = {
    ...event,
    id: crypto.randomUUID(),
    occurredAt: await correctedNow(db),
    createdAt: nextCreatedAt(),
    status: 'pending',
  }
  await db.outbox.add(row)
  return row
}
