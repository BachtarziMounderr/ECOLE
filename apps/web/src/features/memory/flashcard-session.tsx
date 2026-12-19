import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Eye, RotateCcw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import { ListenButton } from '@/features/content/blocks'
import { api, unwrap } from '@/lib/api'
import { enqueue, offlineDb } from '@/lib/offline/db'
import { cn } from '@/lib/cn'
import { errorMessage } from '@/lib/errors'
import { MEMORY_KEY, RATINGS, newEventId, type Card, type Rating } from './memory'

const RATING_STYLE: Record<Rating, string> = {
  again: 'border-danger/50 hover:bg-danger/10',
  hard: 'border-warning/50 hover:bg-warning/10',
  good: 'border-success/50 hover:bg-success/10',
  easy: 'border-primary/50 hover:bg-primary/10',
}

/** Today's review session (REQ-SRS-008/010/011): the answer stays hidden until the learner has
 * tried to recall it; the self-assessment is sent to the server, which schedules the notion.
 * A notion rated "à revoir" comes back at the end of the session (A6). Without a connection
 * (`offline`, or the network drops mid-session) the rating waits in the local queue and is
 * synchronised later (docs/OFFLINE_SYNC.md §4). */
export function FlashcardSession({ cards, language, offline = false }: { cards: Card[]; language: string; offline?: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [queue, setQueue] = useState<Card[]>(cards)
  const [position, setPosition] = useState(0)
  const [revealed, setRevealed] = useState(false)
  const [done, setDone] = useState<Record<Rating, number>>({ again: 0, hard: 0, good: 0, easy: 0 })
  const shownAt = useRef(0)
  const revealButton = useRef<HTMLButtonElement>(null)
  const card = queue[position]

  useEffect(() => {
    shownAt.current = performance.now()
    revealButton.current?.focus()
  }, [position])

  const review = useMutation({
    mutationFn: async (rating: Rating) => {
      if (!card) throw new Error('no card')
      const responseTime = Math.min(Math.round(performance.now() - shownAt.current), 3_600_000)
      const db = offlineDb()
      const queue = async () => {
        if (!db) throw new TypeError('offline')
        await enqueue(db, {
          type: 'review',
          payload: { learner_notion_id: card.learner_notion_id, self_rating: rating, hint_used: false, response_time_ms: responseTime },
          language,
          label: card.front,
        })
        await db.done.put({ language, cardId: card.learner_notion_id, doneAt: new Date().toISOString() })
      }
      if ((offline || !navigator.onLine) && db) return queue()
      try {
        await unwrap(
          api.POST('/api/v1/memory/reviews', {
            body: {
              learner_notion_id: card.learner_notion_id,
              self_rating: rating,
              client_event_id: newEventId(),
              hint_used: false,
              response_time_ms: responseTime,
            },
          }),
        )
      } catch (error) {
        if (error instanceof TypeError && db) return queue()
        throw error
      }
    },
    onSuccess: (_result, rating) => {
      if (!card) return
      setDone((d) => ({ ...d, [rating]: d[rating] + 1 }))
      if (rating === 'again') setQueue((q) => [...q, card])
      setRevealed(false)
      setPosition((p) => p + 1)
      void queryClient.invalidateQueries({ queryKey: MEMORY_KEY })
    },
  })

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.target instanceof HTMLElement && ['INPUT', 'TEXTAREA', 'SELECT'].includes(event.target.tagName)) return
      if (!revealed && event.key === ' ' && event.target === document.body) {
        event.preventDefault()
        setRevealed(true)
      }
      const index = ['1', '2', '3', '4'].indexOf(event.key)
      if (revealed && index >= 0 && !review.isPending) review.mutate(RATINGS[index] as Rating)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [revealed, review])

  if (!card) {
    const total = Object.values(done).reduce((a, b) => a + b, 0)
    return (
      <div className="border-line bg-surface flex flex-col items-start gap-4 rounded-[var(--radius-lg)] border p-6" role="status">
        <h2 className="font-display text-2xl font-semibold">{t('memory.session.finished')}</h2>
        <p className="text-muted">{t('memory.session.summary', { count: total })}</p>
        {offline ? <p className="text-muted">{t('offline.reviewsQueued')}</p> : null}
        <dl className="grid w-full grid-cols-2 gap-3 sm:grid-cols-4">
          {RATINGS.map((rating) => (
            <div key={rating} className={cn('rounded-[var(--radius-md)] border p-3', RATING_STYLE[rating])}>
              <dt className="text-sm">{t(`memory.rating.${rating}`)}</dt>
              <dd className="font-display text-2xl font-semibold tabular-nums">{done[rating]}</dd>
            </div>
          ))}
        </dl>
        {offline ? (
          <Link to="/app/offline" className={buttonVariants()}>
            {t('offline.back')}
          </Link>
        ) : (
          <Link to="/app/review" search={{ lang: language }} className={buttonVariants()}>
            {t('memory.session.back')}
          </Link>
        )}
      </div>
    )
  }

  const remaining = queue.length - position
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
        <p className="text-muted" aria-live="polite">
          {t('memory.session.remaining', { count: remaining })}
        </p>
        <div className="bg-sunken h-2 min-w-40 flex-1 overflow-hidden rounded-full sm:max-w-xs" aria-hidden="true">
          <div className="bg-primary h-full rounded-full transition-[width]" style={{ inlineSize: `${(position / queue.length) * 100}%` }} />
        </div>
      </div>

      <article
        aria-labelledby="card-front"
        className="border-line bg-surface flex min-h-72 flex-col gap-5 rounded-[var(--radius-lg)] border p-6 shadow-[var(--shadow-1)] sm:p-8"
      >
        <div className="flex flex-wrap items-center gap-2">
          <Badge>{t(`memory.kind.${card.kind}`)}</Badge>
          {card.is_new ? <Badge className="border-highlight/60 bg-highlight/15">{t('memory.new')}</Badge> : null}
          {card.status === 'fragile' ? <Badge className="border-danger/50 bg-danger/10">{t('memory.status.fragile')}</Badge> : null}
          {card.personal ? <Badge>{t('memory.personal')}</Badge> : null}
        </div>
        <p id="card-front" lang={card.personal || card.kind !== 'grammar_rule' ? language : undefined} className="font-display text-3xl font-semibold break-words sm:text-4xl">
          {card.front}
        </p>
        {revealed ? (
          <div className="border-line flex flex-col gap-3 border-t pt-5">
            <p className="text-xl">{card.back}</p>
            {card.explanation ? <p className="text-muted">{card.explanation}</p> : null}
            {card.examples.length ? (
              <ul className="flex flex-col gap-1">
                {card.examples.map((example) => (
                  <li key={example} lang={language} className="border-primary/40 border-s-2 ps-3 italic">
                    {example}
                  </li>
                ))}
              </ul>
            ) : null}
            <div>
              <ListenButton text={[card.front, ...card.examples].join('. ')} language={language} />
            </div>
          </div>
        ) : (
          <p className="text-muted mt-auto text-sm">{t('memory.session.recall')}</p>
        )}
      </article>

      {revealed ? (
        <fieldset className="flex flex-col gap-3">
          <legend className="mb-2 font-medium">{t('memory.session.howWell')}</legend>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {RATINGS.map((rating, index) => (
              <button
                key={rating}
                type="button"
                disabled={review.isPending}
                onClick={() => review.mutate(rating)}
                className={cn(
                  'bg-surface flex min-h-16 flex-col items-start rounded-[var(--radius-md)] border-2 px-4 py-2 text-start transition-colors disabled:opacity-55',
                  RATING_STYLE[rating],
                )}
              >
                <span className="font-semibold">
                  {t(`memory.rating.${rating}`)} <kbd className="text-muted ms-1 font-mono text-xs">{index + 1}</kbd>
                </span>
                <span className="text-muted text-sm">{t(`memory.ratingHint.${rating}`)}</span>
              </button>
            ))}
          </div>
        </fieldset>
      ) : (
        <div className="flex flex-wrap gap-3">
          <Button ref={revealButton} size="lg" onClick={() => setRevealed(true)}>
            <Eye /> {t('memory.session.reveal')}
          </Button>
        </div>
      )}
      {review.isError ? (
        <Alert tone="error">
          {errorMessage(review.error, t)}{' '}
          <Button variant="link" onClick={() => review.reset()}>
            <RotateCcw /> {t('common.retry')}
          </Button>
        </Alert>
      ) : null}
    </div>
  )
}
