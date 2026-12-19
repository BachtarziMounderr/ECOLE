import { Check, CloudUpload } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/components/ui/button'
import { initialDraft, readableAnswer, toAnswer, type Draft } from '@/features/learn/answer'
import { ExercisePlayer } from '@/features/learn/exercise-player'
import type { Card } from '@/features/memory/memory'
import { enqueue, offlineDb, type DoneCard, type OfflineExercise, type OfflinePackage, type StoredPackage } from '@/lib/offline/db'
import { useLive } from '@/lib/offline/hooks'

export function useStoredPackages(): StoredPackage[] {
  return useLive((db) => db.packages.toArray(), [], [])
}

export function useStoredPackage(language: string | undefined): StoredPackage | undefined {
  return useLive((db) => (language ? db.packages.get(language) : Promise.resolve(undefined)), [language], undefined)
}

export function useDoneCards(language: string | undefined): DoneCard[] {
  return useLive((db) => (language ? db.done.where('language').equals(language).toArray() : Promise.resolve([])), [language], [])
}

/** Today's offline queue from the package: due reviews first, then new cards within the daily
 * limit; cards already reviewed offline wait for the server's new due date (OFFLINE_SYNC §6.4). */
export function offlineQueue(data: OfflinePackage, done: DoneCard[], now = new Date()): Card[] {
  const seen = new Set(done.map((d) => d.cardId))
  const endOfDay = new Date(now)
  endOfDay.setHours(23, 59, 59, 999)
  const open = data.cards.filter((c) => !seen.has(c.learner_notion_id))
  const due = open
    .filter((c) => !c.is_new && c.due_at && new Date(c.due_at) <= endOfDay)
    .sort((a, b) => Date.parse(a.due_at ?? '') - Date.parse(b.due_at ?? ''))
  const fresh = open.filter((c) => c.is_new).slice(0, data.daily_new_limit)
  return [...due, ...fresh]
}

export function isExpired(stored: StoredPackage, now = Date.now()): boolean {
  return Date.parse(stored.data.expires_at) < now
}

/** An exercise answered without a connection: the answer is queued and graded by the server at
 * the next synchronisation; the expected answer is shown at once where online practice would
 * show it too (DEC-069, DEC-076). */
export function OfflineExerciseCard({
  exercise,
  index,
  language,
  lessonTitle,
}: {
  exercise: OfflineExercise
  index: number
  language: string
  lessonTitle: string
}) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<Draft>(() => initialDraft(exercise))
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const answer = toAnswer(exercise, draft)
  const expected = exercise.expected ? readableAnswer(exercise.type, exercise.expected) : null
  async function save() {
    const db = offlineDb()
    if (!db || !answer) return
    setBusy(true)
    try {
      await enqueue(db, {
        type: 'exercise_answer',
        payload: { exercise_id: exercise.id, answer, hint_used: false },
        language,
        label: t('offline.exerciseLabel', { n: index + 1, lesson: lessonTitle }),
        exerciseType: exercise.type,
      })
      setSaved(true)
    } finally {
      setBusy(false)
    }
  }
  return (
    <article className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-lg)] border p-5" aria-labelledby={`oex-${exercise.id}`}>
      <h3 id={`oex-${exercise.id}`} className="text-muted text-sm font-medium">
        {t('practice.exerciseN', { n: index + 1 })}
      </h3>
      <ExercisePlayer exercise={exercise} language={language} draft={draft} onChange={setDraft} disabled={saved || busy} />
      {saved ? (
        <div role="status" className="border-line bg-sunken flex flex-col gap-2 rounded-[var(--radius-md)] border p-4">
          <p className="flex items-center gap-2 font-medium">
            <CloudUpload className="text-primary size-5" aria-hidden="true" />
            {t('offline.answerQueued')}
          </p>
          {expected ? (
            <p>
              <span className="font-medium">{t('practice.expected')}&nbsp;: </span>
              <span lang={language}>{expected}</span>
            </p>
          ) : (
            <p className="text-muted text-sm">{t('practice.keyHidden')}</p>
          )}
          {exercise.explanation ? <p className="text-sm">{exercise.explanation}</p> : null}
          <div>
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                setSaved(false)
                setDraft(initialDraft(exercise))
              }}
            >
              {t('practice.retry')}
            </Button>
          </div>
        </div>
      ) : (
        <div>
          <Button type="button" disabled={!answer} loading={busy} onClick={() => void save()}>
            <Check /> {t('offline.saveAnswer')}
          </Button>
        </div>
      )}
    </article>
  )
}
