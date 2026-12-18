import { useMutation } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { PracticeCard } from './practice-card'

/** "Train with the AI": exercises written on the fly for this learner from the lesson (and, after
 * a failed assessment, on the notions they missed). Never counted towards validation (DEC-026). */
export function AIPractice({ lessonId, language, focusFailed }: { lessonId: string; language: string; focusFailed: boolean }) {
  const { t } = useTranslation()
  const generate = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/v1/learning/lessons/{lesson_id}/ai-practice', {
          params: { path: { lesson_id: lessonId } },
          body: { count: 5, focus: focusFailed ? 'failed_notions' : 'lesson' },
        }),
      ),
  })
  const batch = generate.data
  return (
    <div className="flex flex-col gap-4">
      <div className="border-line bg-surface flex flex-wrap items-center gap-4 rounded-[var(--radius-lg)] border p-5">
        <Sparkles className="text-highlight size-6" aria-hidden="true" />
        <p className="min-w-60 flex-1 text-sm">{focusFailed ? t('practice.aiLeadFailed') : t('practice.aiLead')}</p>
        <Button type="button" variant="highlight" loading={generate.isPending} onClick={() => generate.mutate()}>
          {batch ? t('practice.aiMore') : t('practice.aiGenerate')}
        </Button>
      </div>
      {generate.isPending ? (
        <p role="status" className="text-muted text-sm">
          {t('practice.aiWorking')}
        </p>
      ) : null}
      {generate.isError ? <Alert tone="error">{errorMessage(generate.error, t)}</Alert> : null}
      {batch ? (
        batch.exercises.length ? (
          <div className="flex flex-col gap-4" key={batch.batch_id}>
            <p className="text-muted text-sm">{t('practice.aiNotCounted')}</p>
            {batch.exercises.map((exercise, i) => (
              <PracticeCard key={exercise.id} exercise={exercise} index={i} language={language} source="ai" />
            ))}
          </div>
        ) : (
          <Alert tone="info">{t('practice.aiNone')}</Alert>
        )
      ) : null}
    </div>
  )
}
