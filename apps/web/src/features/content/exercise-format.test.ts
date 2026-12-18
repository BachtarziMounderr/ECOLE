import { describe, expect, it } from 'vitest'
import { emptyForm, fromExercise, toPayload, type ExerciseForm } from './exercise-format'
import type { ExerciseOut, ExerciseType } from './model'

function roundTrip(type: ExerciseType, form: ExerciseForm): ExerciseForm {
  const { prompt, answer_key } = toPayload(type, form)
  return fromExercise({ type, prompt, answer_key } as unknown as ExerciseOut)
}

describe('exercise format', () => {
  it('matching never shows the answer in display order, and reads back the same pairs', () => {
    const form = {
      ...emptyForm(),
      pairs: [
        { left: 'dog', right: 'chien' },
        { left: 'cat', right: 'chat' },
        { left: 'bird', right: 'oiseau' },
      ],
    }
    const { prompt, answer_key } = toPayload('matching', form)
    expect(prompt.right).toEqual(['chat', 'oiseau', 'chien'])
    const right = prompt.right as string[]
    const pairs = answer_key.pairs as number[]
    expect(pairs.map((j) => right[j])).toEqual(['chien', 'chat', 'oiseau'])
    expect(roundTrip('matching', form).pairs).toEqual(form.pairs)
  })

  it('ordering stores a permutation of the shown items', () => {
    const form = { ...emptyForm(), items: 'I\nam\nhappy' }
    const { prompt, answer_key } = toPayload('ordering', form)
    const shown = prompt.items as string[]
    expect(shown).not.toEqual(['I', 'am', 'happy'])
    expect((answer_key.order as number[]).map((j) => shown[j])).toEqual(['I', 'am', 'happy'])
    expect(roundTrip('ordering', form).items).toBe('I\nam\nhappy')
  })

  it('fill-in-the-blank keeps one list of alternatives per blank', () => {
    const form = { ...emptyForm(), text: 'She ___ to school and ___ home.', blankAnswers: ['goes | walks', 'comes'] }
    expect(toPayload('fill_blank', form).answer_key.answers).toEqual([['goes', 'walks'], ['comes']])
    expect(roundTrip('fill_blank', form).blankAnswers).toEqual(['goes | walks', 'comes'])
  })

  it('round-trips the other types', () => {
    const mcq = { ...emptyForm(), question: 'Past of go?', options: ['goed', 'went', 'gone'], correct: 1 }
    expect(roundTrip('mcq', mcq).correct).toBe(1)
    const card = { ...emptyForm(), front: 'der Hund', back: 'le chien' }
    expect(roundTrip('flashcard', card).back).toBe('le chien')
    const free = { ...emptyForm(), instructions: 'Describe', criteria: 'A\nB', minWords: 10, maxWords: 50 }
    expect(roundTrip('free_text', free).criteria).toBe('A\nB')
  })
})
