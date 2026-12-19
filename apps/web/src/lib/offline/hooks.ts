import { liveQuery } from 'dexie'
import { useEffect, useState, useSyncExternalStore } from 'react'
import { offlineDb, type LinguaDb } from './db'

function subscribeOnline(onChange: () => void): () => void {
  window.addEventListener('online', onChange)
  window.addEventListener('offline', onChange)
  return () => {
    window.removeEventListener('online', onChange)
    window.removeEventListener('offline', onChange)
  }
}

/** The browser's connection state, updated live. */
export function useOnline(): boolean {
  return useSyncExternalStore(
    subscribeOnline,
    () => navigator.onLine,
    () => true,
  )
}

/** A Dexie query that re-renders when its data changes; `fallback` while loading or without a
 * local database (staff, signed out). */
export function useLive<T>(query: (db: LinguaDb) => Promise<T>, deps: unknown[], fallback: T): T {
  const [value, setValue] = useState<T>(fallback)
  const db = offlineDb()
  useEffect(() => {
    if (!db) return
    const subscription = liveQuery(() => query(db)).subscribe({ next: setValue, error: () => undefined })
    return () => subscription.unsubscribe()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the caller lists the query's inputs
  }, [db, ...deps])
  return value
}

export function usePendingCount(): number {
  return useLive((db) => db.outbox.where('status').equals('pending').count(), [], 0)
}
