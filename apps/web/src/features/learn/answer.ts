import type { components } from '@lingua/api-client'

export type LearnerExercise = components['schemas']['LearnerExercise']
export type AnswerResult = components['schemas']['AnswerResult']
export type SubmitResult = components['schemas']['SubmitResult']
export type FailedNotion = components['schemas']['FailedNotion']
export type Feedback = components['schemas']['Feedback']

/** What the learner has entered so far, whatever the exercise type. */
export interface Draft {
  choice?: number
  answers?: string[]
  pairs?: Record<string, string>
  sequence?: string[]
  text?: string
  known?: boolean
}

export const BLANK = '___'

type Prompt = Record<string, unknown>

export const strings = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : [])
export const text = (value: unknown): string => (typeof value === 'string' ? value : '')

/** Text split around its blanks: `parts.length === blanks + 1`. */
export function blankParts(prompt: Prompt): string[] {
  return text(prompt.text).split(BLANK)
}

/** Starting state: ordering items start in the (already shuffled) order served. */
export function initialDraft(exercise: Pick<LearnerExercise, 'type' | 'prompt'>): Draft {
  if (exercise.type === 'ordering') return { sequence: strings(exercise.prompt.items) }
  if (exercise.type === 'fill_blank') return { answers: blankParts(exercise.prompt).slice(1).map(() => '') }
  return {}
}

/** The answer payload the server expects, or `null` while it is incomplete. */
export function toAnswer(exercise: Pick<LearnerExercise, 'type' | 'prompt'>, draft: Draft): Record<string, unknown> | null {
  const p = exercise.prompt
  switch (exercise.type) {
    case 'mcq':
    case 'listening_mcq':
      return draft.choice === undefined ? null : { choice: draft.choice }
    case 'fill_blank': {
      const answers = draft.answers ?? []
      return answers.length && answers.every((a) => a.trim()) ? { answers: answers.map((a) => a.trim()) } : null
    }
    case 'matching': {
      const left = strings(p.left)
      const pairs = draft.pairs ?? {}
      return left.every((l) => pairs[l]) ? { pairs: left.map((l) => [l, pairs[l]]) } : null
    }
    case 'ordering':
      return draft.sequence?.length ? { sequence: draft.sequence } : null
    case 'short_answer':
    case 'free_text':
      return draft.text?.trim() ? { text: draft.text.trim() } : null
    case 'flashcard':
      return draft.known === undefined ? null : { known: draft.known }
    default:
      return null
  }
}

/** Move the item at `index` by `delta` (−1 up, +1 down); unchanged at the edges. */
export function move(sequence: string[], index: number, delta: number): string[] {
  const target = index + delta
  if (target < 0 || target >= sequence.length) return sequence
  const next = [...sequence]
  const [item] = next.splice(index, 1)
  next.splice(target, 0, item as string)
  return next
}

export function wordCount(value: string): number {
  return value.trim() ? value.trim().split(/\s+/).length : 0
}

/** The expected answer, as one readable line (shown after a practice answer). */
export function readableAnswer(type: string, correct: Record<string, unknown>): string {
  switch (type) {
    case 'mcq':
    case 'listening_mcq':
      return text(correct.text)
    case 'fill_blank':
      return strings(correct.answers).join(' ; ')
    case 'matching':
      return (Array.isArray(correct.pairs) ? correct.pairs : [])
        .map((pair) => strings(pair).join(' → '))
        .join(' ; ')
    case 'ordering':
      return strings(correct.sequence).join(' ')
    case 'short_answer':
      return strings(correct.accepted).join(' / ')
    case 'flashcard':
      return [text(correct.back), text(correct.example)].filter(Boolean).join(' — ')
    default:
      return ''
  }
}
