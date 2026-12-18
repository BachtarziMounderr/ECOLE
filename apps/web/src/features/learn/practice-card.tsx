import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { initialDraft, toAnswer, type AnswerResult, type Draft } from './answer'
import { Correction, ExercisePlayer } from './exercise-player'

const SKILLS = ['vocabulary', 'grammar', 'reading', 'listening', 'writing'] as const

/** One exercise answered on its own, corrected at once by the server. `source` says which
 * endpoint grades it: a published exercise of the lesson, or an AI practice item. */
export function PracticeCard({
  exercise,
  index,
  language,
  source,
  context = 'practice',
  onAnswered,
}: {
  exercise: { id: string; type: string; skill: string; prompt: Record<string, unknown> }
  index: number
  language: string
  source: 'lesson' | 'ai'
  context?: 'practice' | 'reinforcement'
  onAnswered?: (result: AnswerResult) => void
}) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<Draft>(() => initialDraft(exercise))
  const [result, setResult] = useState<AnswerResult | null>(null)
  const [started, setStarted] = useState(() => Date.now())
  const answer = toAnswer(exercise, draft)
  const check = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      source === 'ai'
        ? unwrap(api.POST('/api/v1/learning/ai-practice/{item_id}/answer', { params: { path: { item_id: exercise.id } }, body: { answer: payload } }))
        : unwrap(
            api.POST('/api/v1/learning/exercises/{exercise_id}/answer', {
              params: { path: { exercise_id: exercise.id } },
              body: {
                answer: payload,
                context,
                hint_used: false,
                response_time_ms: Math.min(Date.now() - started, 3_600_000),
                client_event_id: crypto.randomUUID(),
              },
            }),
          ),
    onSuccess: (r) => {
      setResult(r)
      onAnswered?.(r)
    },
  })
  const skill = (SKILLS as readonly string[]).includes(exercise.skill) ? t(`content.skill.${exercise.skill}`) : exercise.skill
  return (
    <article className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-lg)] border p-5" aria-labelledby={`ex-${exercise.id}`}>
      <h3 id={`ex-${exercise.id}`} className="text-muted text-sm font-medium">
        {t('practice.exerciseN', { n: index + 1 })} · {skill}
      </h3>
      <ExercisePlayer exercise={exercise} language={language} draft={draft} onChange={setDraft} disabled={check.isPending || result !== null} />
      {check.isError ? <Alert tone="error">{errorMessage(check.error, t)}</Alert> : null}
      {result ? (
        <>
          <Correction type={exercise.type} result={result} />
          <div>
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                setResult(null)
                setDraft(initialDraft(exercise))
                setStarted(Date.now())
                check.reset()
              }}
            >
              {t('practice.retry')}
            </Button>
          </div>
        </>
      ) : (
        <div>
          <Button type="button" disabled={!answer} loading={check.isPending} onClick={() => answer && check.mutate(answer)}>
            {exercise.type === 'free_text' ? t('practice.submitText') : t('practice.check')}
          </Button>
        </div>
      )}
    </article>
  )
}
