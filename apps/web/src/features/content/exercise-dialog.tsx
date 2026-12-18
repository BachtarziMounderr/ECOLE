import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Minus, Plus } from 'lucide-react'
import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { Checkbox, TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { BLANK, blankCount, emptyForm, fromExercise, toPayload, type ExerciseForm } from './exercise-format'
import { EXERCISE_TYPES, fieldErrors, refreshContent, SKILLS, type ExerciseOut, type ExerciseType, type NotionRef } from './model'
import { NotionPicker } from './notion-picker'

type Usage = 'practice' | 'assessment' | 'reinforcement'
type SkillName = (typeof SKILLS)[number]

function Area({ label, hint, value, onChange, rows = 3, required }: { label: string; hint?: ReactNode; value: string; onChange: (v: string) => void; rows?: number; required?: boolean }) {
  const id = useId()
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <textarea
        id={id}
        rows={rows}
        required={required}
        aria-describedby={hint ? `${id}-hint` : undefined}
        className="border-line-strong bg-surface rounded-[var(--radius-sm)] border p-3"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
      {hint ? (
        <p id={`${id}-hint`} className="text-muted text-sm">
          {hint}
        </p>
      ) : null}
    </div>
  )
}

/** Create or edit an exercise. Notions are chosen here when creating; an existing exercise
 * changes its notions through the dedicated action. */
export function ExerciseDialog({
  lessonId,
  language,
  exercise,
  open,
  onOpenChange,
}: {
  lessonId: string
  language: string
  exercise?: ExerciseOut
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [type, setType] = useState<ExerciseType>(exercise?.type ?? 'mcq')
  const [usage, setUsage] = useState<Usage>((exercise?.usage as Usage | undefined) ?? 'practice')
  const [skill, setSkill] = useState<SkillName>((exercise?.skill as SkillName | undefined) ?? 'vocabulary')
  const [difficulty, setDifficulty] = useState(exercise?.difficulty ?? 2)
  const [points, setPoints] = useState(exercise?.points ?? 1)
  const [form, setForm] = useState<ExerciseForm>(exercise ? fromExercise(exercise) : emptyForm())
  const [notions, setNotions] = useState<NotionRef[]>([])
  const set = <K extends keyof ExerciseForm>(key: K, value: ExerciseForm[K]) => setForm((f) => ({ ...f, [key]: value }))

  const save = useMutation({
    mutationFn: async () => {
      const payload = toPayload(type, form)
      if (exercise) {
        return unwrap(
          api.PATCH('/api/v1/content/exercises/{exercise_id}', {
            params: { path: { exercise_id: exercise.id } },
            body: { ...payload, usage, skill, difficulty, points },
          }),
        )
      }
      return unwrap(
        api.POST('/api/v1/content/lessons/{lesson_id}/exercises', {
          params: { path: { lesson_id: lessonId } },
          body: { ...payload, type, usage, skill, difficulty, points, notion_ids: notions.map((n) => n.id) },
        }),
      )
    },
    onSuccess: async () => {
      toast.success(exercise ? t('content.exercise.saved') : t('content.exercise.created'))
      onOpenChange(false)
      await refreshContent(queryClient)
    },
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate()
  }

  const blanks = blankCount(form.text)
  const choice = type === 'mcq' || type === 'listening_mcq'
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={exercise ? t('content.exercise.edit') : t('content.exercise.new')} wide>
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        {save.isError ? (
          <Alert tone="error" title={errorMessage(save.error, t)}>
            {fieldErrors(save.error).length ? (
              <ul className="list-disc ps-5">
                {fieldErrors(save.error).map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
            ) : null}
          </Alert>
        ) : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField label={t('content.exercise.type')} value={type} disabled={Boolean(exercise)} onChange={(e) => setType(e.target.value as ExerciseType)}>
            {EXERCISE_TYPES.map((x) => (
              <option key={x} value={x}>
                {t(`content.exerciseType.${x}`)}
              </option>
            ))}
          </SelectField>
          <SelectField label={t('content.exercise.usage')} value={usage} onChange={(e) => setUsage(e.target.value as Usage)} hint={t(`content.usageHelp.${usage}`)}>
            {(['practice', 'assessment', 'reinforcement'] as Usage[]).map((u) => (
              <option key={u} value={u}>
                {t(`content.usage.${u}`)}
              </option>
            ))}
          </SelectField>
        </div>

        {choice ? (
          <>
            {type === 'listening_mcq' ? (
              <Area label={t('content.exercise.audioText')} hint={t('content.exercise.audioHint')} value={form.audioText} onChange={(v) => set('audioText', v)} required />
            ) : null}
            <TextField
              label={type === 'listening_mcq' ? t('content.exercise.questionOptional') : t('content.exercise.question')}
              value={form.question}
              onChange={(e) => set('question', e.target.value)}
              maxLength={1000}
            />
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1 text-sm font-medium">{t('content.exercise.options')}</legend>
              {form.options.map((option, i) => (
                <div key={i} className="flex items-center gap-2">
                  <input
                    type="radio"
                    name="correct"
                    className="accent-primary size-5"
                    checked={form.correct === i}
                    onChange={() => set('correct', i)}
                    aria-label={t('content.exercise.markCorrect', { n: i + 1 })}
                  />
                  <TextField
                    label={t('content.exercise.option', { n: i + 1 })}
                    className="flex-1"
                    value={option}
                    maxLength={200}
                    onChange={(e) => set('options', form.options.map((o, j) => (j === i ? e.target.value : o)))}
                  />
                </div>
              ))}
              <div className="flex gap-2">
                <Button type="button" variant="ghost" size="sm" disabled={form.options.length >= 5} onClick={() => set('options', [...form.options, ''])}>
                  <Plus /> {t('content.exercise.addOption')}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={form.options.length <= 3}
                  onClick={() => setForm((f) => ({ ...f, options: f.options.slice(0, -1), correct: Math.min(f.correct, f.options.length - 2) }))}
                >
                  <Minus /> {t('content.exercise.removeOption')}
                </Button>
              </div>
            </fieldset>
          </>
        ) : null}

        {type === 'fill_blank' ? (
          <>
            <Area label={t('content.exercise.blankText')} hint={t('content.exercise.blankHint', { blank: BLANK })} value={form.text} onChange={(v) => set('text', v)} required />
            <TextField label={t('content.exercise.learnerHint')} hint={t('content.exercise.learnerHintHelp')} optional value={form.hint} maxLength={200} onChange={(e) => set('hint', e.target.value)} />
            {Array.from({ length: blanks }, (_, i) => (
              <TextField
                key={i}
                label={t('content.exercise.blankAnswer', { n: i + 1 })}
                hint={i === 0 ? t('content.exercise.alternativesHint') : undefined}
                value={form.blankAnswers[i] ?? ''}
                onChange={(e) => {
                  const next = [...form.blankAnswers]
                  next[i] = e.target.value
                  set('blankAnswers', next)
                }}
              />
            ))}
          </>
        ) : null}

        {type === 'short_answer' ? (
          <>
            <TextField label={t('content.exercise.question')} value={form.question} onChange={(e) => set('question', e.target.value)} maxLength={1000} />
            <Area label={t('content.exercise.accepted')} hint={t('content.exercise.onePerLine')} value={form.accepted} onChange={(v) => set('accepted', v)} />
          </>
        ) : null}

        {type === 'fill_blank' || type === 'short_answer' ? (
          <Checkbox label={t('content.exercise.caseSensitive')} checked={form.caseSensitive} onChange={(e) => set('caseSensitive', e.target.checked)} />
        ) : null}

        {type === 'matching' ? (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">{t('content.exercise.pairs')}</legend>
            <p className="text-muted text-sm">{t('content.exercise.pairsHint')}</p>
            {form.pairs.map((pair, i) => (
              <div key={i} className="grid grid-cols-2 gap-2">
                <TextField
                  label={t('content.exercise.left', { n: i + 1 })}
                  value={pair.left}
                  maxLength={200}
                  onChange={(e) => set('pairs', form.pairs.map((p, j) => (j === i ? { ...p, left: e.target.value } : p)))}
                />
                <TextField
                  label={t('content.exercise.right', { n: i + 1 })}
                  value={pair.right}
                  maxLength={200}
                  onChange={(e) => set('pairs', form.pairs.map((p, j) => (j === i ? { ...p, right: e.target.value } : p)))}
                />
              </div>
            ))}
            <div className="flex gap-2">
              <Button type="button" variant="ghost" size="sm" disabled={form.pairs.length >= 8} onClick={() => set('pairs', [...form.pairs, { left: '', right: '' }])}>
                <Plus /> {t('content.exercise.addPair')}
              </Button>
              <Button type="button" variant="ghost" size="sm" disabled={form.pairs.length <= 2} onClick={() => set('pairs', form.pairs.slice(0, -1))}>
                <Minus /> {t('content.exercise.removePair')}
              </Button>
            </div>
          </fieldset>
        ) : null}

        {type === 'ordering' ? (
          <Area label={t('content.exercise.items')} hint={t('content.exercise.itemsHint')} value={form.items} onChange={(v) => set('items', v)} rows={5} />
        ) : null}

        {type === 'free_text' ? (
          <>
            <Area label={t('content.exercise.instructions')} value={form.instructions} onChange={(v) => set('instructions', v)} required />
            <div className="grid grid-cols-2 gap-4">
              <TextField label={t('content.exercise.minWords')} type="number" min={0} max={500} value={form.minWords} onChange={(e) => set('minWords', Number(e.target.value))} />
              <TextField label={t('content.exercise.maxWords')} type="number" min={1} max={500} value={form.maxWords} onChange={(e) => set('maxWords', Number(e.target.value))} />
            </div>
            <Area label={t('content.exercise.criteria')} hint={t('content.exercise.criteriaHint')} value={form.criteria} onChange={(v) => set('criteria', v)} />
            <Area label={t('content.exercise.modelAnswer')} value={form.modelAnswer} onChange={(v) => set('modelAnswer', v)} />
          </>
        ) : null}

        {type === 'flashcard' ? (
          <>
            <TextField label={t('content.exercise.front')} value={form.front} onChange={(e) => set('front', e.target.value)} maxLength={200} />
            <TextField label={t('content.exercise.back')} value={form.back} onChange={(e) => set('back', e.target.value)} maxLength={300} />
            <TextField label={t('content.exercise.example')} optional value={form.example} onChange={(e) => set('example', e.target.value)} maxLength={1000} />
          </>
        ) : null}

        <TextField label={t('content.exercise.explanation')} optional hint={t('content.exercise.explanationHint')} value={form.explanation} onChange={(e) => set('explanation', e.target.value)} maxLength={1000} />

        <div className="grid gap-4 sm:grid-cols-3">
          <SelectField label={t('content.exercise.skill')} value={skill} onChange={(e) => setSkill(e.target.value as SkillName)}>
            {SKILLS.map((s) => (
              <option key={s} value={s}>
                {t(`content.skill.${s}`)}
              </option>
            ))}
          </SelectField>
          <SelectField label={t('content.exercise.difficulty')} value={difficulty} onChange={(e) => setDifficulty(Number(e.target.value))}>
            {[1, 2, 3, 4, 5].map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </SelectField>
          <TextField label={t('content.exercise.points')} type="number" min={1} max={20} value={points} onChange={(e) => setPoints(Number(e.target.value))} />
        </div>

        {!exercise ? <NotionPicker language={language} value={notions} onChange={setNotions} /> : null}
        {usage === 'assessment' && !exercise && notions.length === 0 ? <Alert tone="info">{t('content.exercise.assessmentNeedsNotion')}</Alert> : null}

        <div className="flex justify-end gap-3 pt-2">
          <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" loading={save.isPending}>
            {exercise ? t('common.save') : t('content.exercise.create')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
