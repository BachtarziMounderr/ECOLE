import { ArrowDown, ArrowUp, Check, Sparkles, X } from 'lucide-react'
import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { SelectField } from '@/components/ui/select'
import { ListenButton } from '@/features/content/blocks'
import { cn } from '@/lib/cn'
import { blankParts, move, readableAnswer, strings, text, wordCount, type AnswerResult, type Draft, type Feedback } from './answer'

const inputClass =
  'h-11 rounded-[var(--radius-sm)] border border-line-strong bg-surface px-3 text-base text-fg disabled:bg-sunken disabled:text-muted'

interface PlayerProps {
  exercise: { id: string; type: string; prompt: Record<string, unknown> }
  language: string
  draft: Draft
  onChange: (draft: Draft) => void
  disabled?: boolean
}

/** One exercise as the learner answers it. Controlled: the parent keeps the draft. Every type is
 * keyboard-operable (radios, inputs, selects, up/down buttons) and labelled for screen readers. */
export function ExercisePlayer({ exercise, language, draft, onChange, disabled }: PlayerProps) {
  const { t } = useTranslation()
  const id = useId()
  const p = exercise.prompt
  switch (exercise.type) {
    case 'mcq':
    case 'listening_mcq': {
      const question = text(p.question) || (exercise.type === 'listening_mcq' ? t('practice.listenQuestion') : '')
      return (
        <fieldset className="flex flex-col gap-3" disabled={disabled}>
          <legend className="mb-2 font-medium">{question}</legend>
          {exercise.type === 'listening_mcq' ? <ListenButton text={text(p.audio_text)} language={language} /> : null}
          {strings(p.options).map((option, i) => (
            <label
              key={i}
              className={cn(
                'border-line flex min-h-11 cursor-pointer items-center gap-3 rounded-[var(--radius-md)] border px-3 py-2',
                draft.choice === i && 'border-primary bg-primary/5',
              )}
            >
              <input
                type="radio"
                name={id}
                className="accent-[var(--color-primary)] size-4"
                checked={draft.choice === i}
                onChange={() => onChange({ ...draft, choice: i })}
              />
              <span lang={language}>{option}</span>
            </label>
          ))}
        </fieldset>
      )
    }
    case 'fill_blank': {
      const parts = blankParts(p)
      const answers = draft.answers ?? []
      return (
        <div className="flex flex-col gap-2">
          {text(p.hint) ? (
            <p className="text-muted text-sm">
              {t('practice.hint')}&nbsp;: <span lang={language}>{text(p.hint)}</span>
            </p>
          ) : null}
          <p className="leading-[2.6] whitespace-pre-line" lang={language}>
            {parts.map((part, i) => (
              <span key={i}>
                {part}
                {i < parts.length - 1 ? (
                  <input
                    aria-label={t('practice.blank', { n: i + 1 })}
                    className={cn(inputClass, 'mx-1 h-9 w-36 align-baseline')}
                    value={answers[i] ?? ''}
                    disabled={disabled}
                    autoComplete="off"
                    autoCapitalize="off"
                    spellCheck={false}
                    onChange={(e) => {
                      const next = [...answers]
                      next[i] = e.target.value
                      onChange({ ...draft, answers: next })
                    }}
                  />
                ) : null}
              </span>
            ))}
          </p>
        </div>
      )
    }
    case 'matching': {
      const right = strings(p.right)
      return (
        <div className="flex flex-col gap-3">
          <p className="font-medium">{t('practice.matchingTitle')}</p>
          {strings(p.left).map((left) => (
            <SelectField
              key={left}
              label={left}
              value={draft.pairs?.[left] ?? ''}
              disabled={disabled}
              onChange={(e) => onChange({ ...draft, pairs: { ...draft.pairs, [left]: e.target.value } })}
            >
              <option value="">{t('practice.choose')}</option>
              {right.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </SelectField>
          ))}
        </div>
      )
    }
    case 'ordering': {
      const sequence = draft.sequence ?? strings(p.items)
      return (
        <div className="flex flex-col gap-2">
          <p className="font-medium">{t('practice.orderingTitle')}</p>
          <p className="border-line bg-sunken rounded-[var(--radius-md)] border px-3 py-2 text-lg" lang={language} aria-live="polite">
            {sequence.join(' ')}
          </p>
          <ol className="flex flex-col gap-1.5">
            {sequence.map((item, i) => (
              <li key={`${item}-${i}`} className="border-line flex items-center gap-2 rounded-[var(--radius-sm)] border px-3 py-1">
                <span className="text-muted w-6 font-mono text-sm">{i + 1}</span>
                <span className="flex-1" lang={language}>
                  {item}
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  disabled={disabled || i === 0}
                  aria-label={t('practice.moveUp', { item })}
                  onClick={() => onChange({ ...draft, sequence: move(sequence, i, -1) })}
                >
                  <ArrowUp />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  disabled={disabled || i === sequence.length - 1}
                  aria-label={t('practice.moveDown', { item })}
                  onClick={() => onChange({ ...draft, sequence: move(sequence, i, 1) })}
                >
                  <ArrowDown />
                </Button>
              </li>
            ))}
          </ol>
        </div>
      )
    }
    case 'short_answer':
      return (
        <div className="flex flex-col gap-2">
          <label htmlFor={id} className="font-medium">
            {text(p.question)}
          </label>
          <input
            id={id}
            className={inputClass}
            lang={language}
            value={draft.text ?? ''}
            disabled={disabled}
            autoComplete="off"
            onChange={(e) => onChange({ ...draft, text: e.target.value })}
          />
        </div>
      )
    case 'free_text': {
      const words = wordCount(draft.text ?? '')
      const min = Number(p.min_words ?? 0)
      const max = Number(p.max_words ?? 200)
      return (
        <div className="flex flex-col gap-2">
          <label htmlFor={id} className="font-medium whitespace-pre-line">
            {text(p.instructions)}
          </label>
          <textarea
            id={id}
            rows={6}
            lang={language}
            className="border-line-strong bg-surface text-fg rounded-[var(--radius-sm)] border p-3 text-base"
            value={draft.text ?? ''}
            disabled={disabled}
            aria-describedby={`${id}-count`}
            onChange={(e) => onChange({ ...draft, text: e.target.value })}
          />
          <p id={`${id}-count`} className={cn('text-sm', words > max ? 'text-danger' : 'text-muted')}>
            {t('practice.words', { count: words, min, max })}
          </p>
        </div>
      )
    }
    case 'flashcard':
      return (
        <div className="flex flex-col gap-3">
          <p className="text-xl font-medium" lang={language}>
            {text(p.front)}
          </p>
          <div className="flex flex-wrap gap-2" role="group" aria-label={t('practice.knowQuestion')}>
            <Button
              type="button"
              variant={draft.known === true ? 'primary' : 'secondary'}
              aria-pressed={draft.known === true}
              disabled={disabled}
              onClick={() => onChange({ ...draft, known: true })}
            >
              {t('practice.known')}
            </Button>
            <Button
              type="button"
              variant={draft.known === false ? 'primary' : 'secondary'}
              aria-pressed={draft.known === false}
              disabled={disabled}
              onClick={() => onChange({ ...draft, known: false })}
            >
              {t('practice.unknown')}
            </Button>
          </div>
        </div>
      )
    default:
      return <Alert tone="info">{t('practice.unsupported')}</Alert>
  }
}

/** The correction after a practice answer: verdict, expected answer, explanation, AI feedback. */
export function Correction({ type, result }: { type: string; result: AnswerResult }) {
  const { t } = useTranslation()
  const expected = result.correct_answer ? readableAnswer(type, result.correct_answer) : null
  return (
    <div
      role="status"
      className={cn(
        'flex flex-col gap-2 rounded-[var(--radius-md)] border p-4',
        result.is_correct ? 'border-success/40 bg-success/8' : 'border-danger/40 bg-danger/8',
      )}
    >
      <p className="flex items-center gap-2 font-medium">
        {result.is_correct ? <Check className="text-success size-5" aria-hidden="true" /> : <X className="text-danger size-5" aria-hidden="true" />}
        {result.is_correct ? t('practice.right') : type === 'free_text' ? t('practice.toImprove') : t('practice.wrong')}
      </p>
      {!result.is_correct && expected ? (
        <p>
          <span className="font-medium">{t('practice.expected')}&nbsp;: </span>
          {expected}
        </p>
      ) : null}
      {!result.is_correct && !result.correct_answer && type !== 'free_text' ? (
        <p className="text-muted text-sm">{t('practice.keyHidden')}</p>
      ) : null}
      {result.explanation ? <p className="text-sm">{result.explanation}</p> : null}
      {result.feedback ? <AIFeedback feedback={result.feedback} /> : null}
    </div>
  )
}

export function AIFeedback({ feedback }: { feedback: Feedback }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-2 text-sm">
      <p className="text-muted flex items-center gap-1.5">
        <Sparkles className="size-4" aria-hidden="true" /> {t('practice.aiCorrected')}
      </p>
      {!feedback.on_topic ? <p className="text-danger">{t('practice.offTopic')}</p> : null}
      {feedback.too_short ? <p className="text-danger">{t('practice.tooShort')}</p> : null}
      <ul className="flex flex-col gap-1">
        {feedback.criteria.map((c, i) => (
          <li key={i} className="flex gap-2">
            {c.met ? <Check className="text-success mt-0.5 size-4 shrink-0" aria-hidden="true" /> : <X className="text-danger mt-0.5 size-4 shrink-0" aria-hidden="true" />}
            <span>
              <span className="sr-only">{c.met ? t('practice.criterionMet') : t('practice.criterionMissed')}</span>
              {String(c.criterion ?? '')}
              {c.comment ? <span className="text-muted"> — {String(c.comment)}</span> : null}
            </span>
          </li>
        ))}
      </ul>
      {feedback.corrections.length ? (
        <ul className="flex flex-col gap-1">
          {feedback.corrections.map((c, i) => (
            <li key={i}>
              <span className="line-through">{String(c.original ?? '')}</span> → <span className="font-medium">{String(c.corrected ?? '')}</span>
              {c.explanation_fr ? <span className="text-muted"> — {String(c.explanation_fr)}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {feedback.feedback ? <p>{feedback.feedback}</p> : null}
    </div>
  )
}
