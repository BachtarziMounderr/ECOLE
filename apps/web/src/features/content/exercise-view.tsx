import { Check } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { fromExercise } from './exercise-format'
import type { ExerciseOut } from './model'

/** What the author checks before publishing: the question as students will read it, with the
 * expected answer spelled out. Never shown to students (they get the exercise without its key). */
export function ExercisePreview({ exercise }: { exercise: ExerciseOut }) {
  const { t } = useTranslation()
  const f = fromExercise(exercise)
  const answer = (label: string, value: string) =>
    value ? (
      <p className="text-sm">
        <span className="font-medium">{label}&nbsp;: </span>
        {value}
      </p>
    ) : null
  return (
    <div className="flex flex-col gap-2">
      {(() => {
        switch (exercise.type) {
          case 'mcq':
          case 'listening_mcq':
            return (
              <>
                {exercise.type === 'listening_mcq' ? answer(t('content.preview.heard'), f.audioText) : null}
                {f.question ? <p className="font-medium">{f.question}</p> : null}
                <ol className="flex flex-col gap-1">
                  {f.options.map((o, i) => (
                    <li key={i} className={i === f.correct ? 'text-success flex items-center gap-2 font-medium' : 'flex items-center gap-2 ps-6'}>
                      {i === f.correct ? (
                        <>
                          <Check className="size-4" aria-hidden="true" />
                          <span className="sr-only">{t('content.preview.correct')}</span>
                        </>
                      ) : null}
                      {o}
                    </li>
                  ))}
                </ol>
              </>
            )
          case 'fill_blank':
            return (
              <>
                <p className="font-medium whitespace-pre-line">{f.text}</p>
                {answer(t('practice.hint'), f.hint)}
                {answer(t('content.preview.answers'), f.blankAnswers.join(' ; '))}
              </>
            )
          case 'short_answer':
            return (
              <>
                <p className="font-medium">{f.question}</p>
                {answer(t('content.preview.accepted'), f.accepted.split('\n').join(' ; '))}
              </>
            )
          case 'matching':
            return (
              <ul className="flex flex-col gap-1">
                {f.pairs.map((p, i) => (
                  <li key={i}>
                    {p.left} <span aria-hidden="true">⟷</span>
                    <span className="sr-only">{t('content.preview.matches')}</span> {p.right}
                  </li>
                ))}
              </ul>
            )
          case 'ordering':
            return (
              <ol className="list-decimal ps-6">
                {f.items.split('\n').map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ol>
            )
          case 'free_text':
            return (
              <>
                <p className="font-medium">{f.instructions}</p>
                <p className="text-muted text-sm">{t('content.preview.words', { min: f.minWords, max: f.maxWords })}</p>
                {answer(t('content.preview.criteria'), f.criteria.split('\n').join(' ; '))}
              </>
            )
          case 'flashcard':
            return (
              <>
                <p className="font-medium">{f.front}</p>
                {answer(t('content.preview.back'), f.back)}
                {answer(t('content.preview.example'), f.example)}
              </>
            )
        }
      })()}
      {answer(t('content.preview.explanation'), f.explanation)}
      {exercise.source_excerpt ? (
        <blockquote className="border-highlight text-muted border-s-4 ps-3 text-sm">
          {t('content.preview.source')}&nbsp;: «&nbsp;{exercise.source_excerpt}&nbsp;»
        </blockquote>
      ) : null}
    </div>
  )
}
