import type { ExerciseOut, ExerciseType } from './model'

/** Editable form of an exercise, whatever its type (the server validates the result). */
export interface ExerciseForm {
  question: string
  options: string[]
  correct: number
  explanation: string
  audioText: string
  text: string
  hint: string
  blankAnswers: string[]
  caseSensitive: boolean
  accepted: string
  pairs: { left: string; right: string }[]
  items: string
  instructions: string
  minWords: number
  maxWords: number
  criteria: string
  modelAnswer: string
  front: string
  back: string
  example: string
}

export const BLANK = '___'

export function emptyForm(): ExerciseForm {
  return {
    question: '',
    options: ['', '', ''],
    correct: 0,
    explanation: '',
    audioText: '',
    text: '',
    hint: '',
    blankAnswers: [],
    caseSensitive: false,
    accepted: '',
    pairs: [
      { left: '', right: '' },
      { left: '', right: '' },
    ],
    items: '',
    instructions: '',
    minWords: 0,
    maxWords: 120,
    criteria: '',
    modelAnswer: '',
    front: '',
    back: '',
    example: '',
  }
}

const lines = (value: string) =>
  value
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)

const alternatives = (value: string) =>
  value
    .split('|')
    .map((v) => v.trim())
    .filter(Boolean)

export function blankCount(text: string): number {
  return text.split(BLANK).length - 1
}

/** Shown order of the right column / items: shifted by one, so that it never gives the answer
 * away (the learner screen shuffles again). */
function shifted<T>(values: T[]): T[] {
  return values.length < 2 ? values : [...values.slice(1), ...values.slice(0, 1)]
}

function optional(value: string): string | undefined {
  return value.trim() ? value.trim() : undefined
}

export function toPayload(type: ExerciseType, f: ExerciseForm): { prompt: Record<string, unknown>; answer_key: Record<string, unknown> } {
  const explanation = optional(f.explanation)
  switch (type) {
    case 'mcq':
      return { prompt: { question: f.question, options: f.options }, answer_key: { correct_index: f.correct, explanation } }
    case 'listening_mcq':
      return {
        prompt: { audio_text: f.audioText, question: optional(f.question), options: f.options },
        answer_key: { correct_index: f.correct, explanation },
      }
    case 'fill_blank':
      return {
        prompt: { text: f.text, hint: optional(f.hint) },
        answer_key: {
          answers: f.blankAnswers.slice(0, blankCount(f.text)).map(alternatives),
          case_sensitive: f.caseSensitive,
          explanation,
        },
      }
    case 'short_answer':
      return { prompt: { question: f.question }, answer_key: { accepted: lines(f.accepted), case_sensitive: f.caseSensitive, explanation } }
    case 'matching': {
      const pairs = f.pairs.filter((p) => p.left.trim() || p.right.trim())
      const n = pairs.length
      return {
        prompt: { left: pairs.map((p) => p.left), right: shifted(pairs.map((p) => p.right)) },
        // right shown at j holds rights[(j + 1) % n]: left i's match sits at (i - 1 + n) % n.
        answer_key: { pairs: pairs.map((_, i) => (i - 1 + n) % n), explanation },
      }
    }
    case 'ordering': {
      const items = lines(f.items)
      const n = items.length
      return {
        prompt: { items: shifted(items) },
        answer_key: { order: items.map((_, k) => (k - 1 + n) % n), explanation },
      }
    }
    case 'free_text':
      return {
        prompt: { instructions: f.instructions, min_words: f.minWords, max_words: f.maxWords },
        answer_key: { criteria: lines(f.criteria), model_answer: optional(f.modelAnswer), explanation },
      }
    case 'flashcard':
      return { prompt: { front: f.front }, answer_key: { back: f.back, example: optional(f.example), explanation } }
  }
}

type Json = Record<string, unknown>
const str = (v: unknown) => (typeof v === 'string' ? v : '')
const strs = (v: unknown) => (Array.isArray(v) ? v.map(str) : [])
const nums = (v: unknown) => (Array.isArray(v) ? v.map((n) => Number(n)) : [])

export function fromExercise(exercise: ExerciseOut): ExerciseForm {
  const p = exercise.prompt as Json
  const k = exercise.answer_key as Json
  const f = emptyForm()
  f.explanation = str(k.explanation)
  f.caseSensitive = Boolean(k.case_sensitive)
  switch (exercise.type) {
    case 'mcq':
    case 'listening_mcq':
      f.question = str(p.question)
      f.audioText = str(p.audio_text)
      f.options = strs(p.options)
      f.correct = Number(k.correct_index ?? 0)
      break
    case 'fill_blank':
      f.text = str(p.text)
      f.hint = str(p.hint)
      f.blankAnswers = (Array.isArray(k.answers) ? k.answers : []).map((a) => strs(a).join(' | '))
      break
    case 'short_answer':
      f.question = str(p.question)
      f.accepted = strs(k.accepted).join('\n')
      break
    case 'matching': {
      const left = strs(p.left)
      const right = strs(p.right)
      const pairs = nums(k.pairs)
      f.pairs = left.map((l, i) => ({ left: l, right: right[pairs[i] ?? -1] ?? '' }))
      break
    }
    case 'ordering': {
      const shown = strs(p.items)
      f.items = nums(k.order)
        .map((j) => shown[j])
        .join('\n')
      break
    }
    case 'free_text':
      f.instructions = str(p.instructions)
      f.minWords = Number(p.min_words ?? 0)
      f.maxWords = Number(p.max_words ?? 120)
      f.criteria = strs(k.criteria).join('\n')
      f.modelAnswer = str(k.model_answer)
      break
    case 'flashcard':
      f.front = str(p.front)
      f.back = str(k.back)
      f.example = str(k.example)
      break
  }
  return f
}
