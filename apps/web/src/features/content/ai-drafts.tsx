import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox, TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDateTime } from '@/lib/format'
import { GENERATED_TYPES, refreshContent, type AIJobOut, type DocumentOut, type LessonDetail } from './model'

type Kind = AIJobOut['kind']
type GeneratedType = Exclude<(typeof GENERATED_TYPES)[number], 'flashcard'>

const STATUS_STYLE: Record<AIJobOut['status'], string> = {
  queued: 'border-info/50 bg-info/10',
  running: 'border-info/50 bg-info/10',
  succeeded: 'border-success/50 bg-success/10',
  failed: 'border-danger/50 bg-danger/10',
}

function count(summary: Record<string, unknown>, key: string): number {
  const v = summary[key]
  return Array.isArray(v) ? v.length : 0
}

/** REQ-AI-004..011: the AI proposes drafts from the lesson text or one of its PDFs; nothing
 * reaches students until the author has reviewed and published each exercise. */
export function AIDrafts({ lesson, documents }: { lesson: LessonDetail; documents: DocumentOut[] }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [kind, setKind] = useState<Kind>('exercises')
  const [source, setSource] = useState<'lesson_text' | 'document'>(documents.length ? 'document' : 'lesson_text')
  const [documentId, setDocumentId] = useState(documents[0]?.id ?? '')
  const [n, setN] = useState(5)
  const [usage, setUsage] = useState<'practice' | 'assessment'>('practice')
  const [types, setTypes] = useState<GeneratedType[]>(['mcq', 'fill_blank'])
  // One key per submitted form: a double click or a retry after a network error never creates two jobs.
  const idempotencyKey = useRef(crypto.randomUUID())
  const jobs = useQuery({
    queryKey: ['content', 'ai-jobs', lesson.id],
    queryFn: () => unwrap(api.GET('/api/v1/content/ai-jobs', { params: { query: { lesson_id: lesson.id } } })),
    refetchInterval: (q) => (q.state.data?.some((j) => j.status === 'queued' || j.status === 'running') ? 2000 : false),
  })
  const active = jobs.data?.filter((j) => j.status === 'queued' || j.status === 'running') ?? []
  // When a job we saw running finishes, reload the lesson so its new drafts appear.
  const running = useRef<Set<string>>(new Set())
  useEffect(() => {
    if (!jobs.data) return
    let finished = false
    for (const job of jobs.data) {
      if (job.status === 'queued' || job.status === 'running') running.current.add(job.id)
      else if (running.current.delete(job.id)) finished = true
    }
    if (finished) void refreshContent(queryClient)
  }, [jobs.data, queryClient])
  const request = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/v1/content/lessons/{lesson_id}/ai-jobs', {
          params: { path: { lesson_id: lesson.id }, header: { 'Idempotency-Key': idempotencyKey.current } },
          body: {
            kind,
            source,
            document_id: source === 'document' ? documentId : null,
            params: { count: n, usage, types: kind === 'exercises' ? types : [] },
          },
        }),
      ),
    onSuccess: async () => {
      idempotencyKey.current = crypto.randomUUID()
      toast.success(t('content.ai.requested'))
      await queryClient.invalidateQueries({ queryKey: ['content', 'ai-jobs', lesson.id] })
    },
  })
  function submit(event: FormEvent) {
    event.preventDefault()
    request.mutate()
  }
  const toggle = (type: GeneratedType, on: boolean) => setTypes((ts) => (on ? [...ts, type] : ts.filter((x) => x !== type)))
  const invalid = (kind === 'exercises' && types.length === 0) || (source === 'document' && !documentId)
  return (
    <Section title={t('content.ai.title')} description={t('content.ai.help')}>
      <form onSubmit={submit} className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-md)] border p-5" noValidate>
        <div className="grid gap-4 sm:grid-cols-3">
          <SelectField label={t('content.ai.kind')} value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
            {(['exercises', 'flashcards', 'notions'] as Kind[]).map((k) => (
              <option key={k} value={k}>
                {t(`content.ai.kinds.${k}`)}
              </option>
            ))}
          </SelectField>
          <SelectField label={t('content.ai.source')} value={source} onChange={(e) => setSource(e.target.value as typeof source)}>
            <option value="lesson_text">{t('content.ai.sources.lesson_text')}</option>
            <option value="document" disabled={!documents.length}>
              {t('content.ai.sources.document')}
            </option>
          </SelectField>
          <TextField label={t('content.ai.count')} type="number" min={1} max={20} value={n} onChange={(e) => setN(Number(e.target.value))} />
        </div>
        {source === 'document' && documents.length ? (
          <SelectField label={t('content.ai.document')} value={documentId} onChange={(e) => setDocumentId(e.target.value)}>
            {documents.map((d) => (
              <option key={d.id} value={d.id}>
                {d.original_filename}
              </option>
            ))}
          </SelectField>
        ) : null}
        {!documents.length ? <p className="text-muted text-sm">{t('content.ai.noDocument')}</p> : null}
        {kind === 'exercises' ? (
          <>
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1 text-sm font-medium">{t('content.ai.types')}</legend>
              <div className="grid gap-2 sm:grid-cols-2">
                {(GENERATED_TYPES as GeneratedType[]).map((type) => (
                  <Checkbox key={type} label={t(`content.exerciseType.${type}`)} checked={types.includes(type)} onChange={(e) => toggle(type, e.target.checked)} />
                ))}
              </div>
            </fieldset>
            <SelectField label={t('content.exercise.usage')} value={usage} onChange={(e) => setUsage(e.target.value as typeof usage)} hint={t(`content.usageHelp.${usage}`)}>
              <option value="practice">{t('content.usage.practice')}</option>
              <option value="assessment">{t('content.usage.assessment')}</option>
            </SelectField>
          </>
        ) : null}
        {request.isError ? <Alert tone="error">{errorMessage(request.error, t)}</Alert> : null}
        <div>
          <Button type="submit" loading={request.isPending} disabled={invalid || active.length > 0}>
            <Sparkles /> {t('content.ai.generate')}
          </Button>
          {active.length > 0 ? (
            <p className="text-muted mt-2 text-sm" role="status">
              {t('content.ai.inProgress')}
            </p>
          ) : null}
        </div>
      </form>
      {jobs.data?.length ? (
        <ul className="flex flex-col gap-2" aria-label={t('content.ai.history')}>
          {jobs.data.map((job) => (
            <li key={job.id} className="border-line flex flex-wrap items-center gap-3 rounded-[var(--radius-md)] border px-4 py-3 text-sm">
              <Badge className={STATUS_STYLE[job.status]}>{t(`content.ai.status.${job.status}`)}</Badge>
              <span className="font-medium">{t(`content.ai.kinds.${job.kind}`)}</span>
              <span className="text-muted">{formatDateTime(job.created_at)}</span>
              {job.status === 'succeeded' ? (
                <span>
                  {t('content.ai.result', {
                    exercises: count(job.result_summary, 'created_exercise_ids'),
                    notions: count(job.result_summary, 'created_notion_ids'),
                    rejected: count(job.result_summary, 'rejected_items'),
                  })}
                </span>
              ) : null}
              {job.status === 'failed' ? <span className="text-danger">{t(`content.ai.errors.${job.error_code ?? 'unknown'}`, { defaultValue: t('content.ai.errors.unknown') })}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </Section>
  )
}
