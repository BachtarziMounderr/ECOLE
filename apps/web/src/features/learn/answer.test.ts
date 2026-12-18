import { describe, expect, it } from 'vitest'
import { initialDraft, move, readableAnswer, toAnswer, wordCount } from './answer'

describe('learner answers', () => {
  it('builds the payload of each type only when complete', () => {
    const mcq = { type: 'mcq', prompt: { question: 'q', options: ['a', 'b', 'c'] } }
    expect(toAnswer(mcq, {})).toBeNull()
    expect(toAnswer(mcq, { choice: 0 })).toEqual({ choice: 0 })

    const fill = { type: 'fill_blank', prompt: { text: 'I ___ home and ___ TV.' } }
    expect(initialDraft(fill)).toEqual({ answers: ['', ''] })
    expect(toAnswer(fill, { answers: ['went', ''] })).toBeNull()
    expect(toAnswer(fill, { answers: [' went ', 'watched'] })).toEqual({ answers: ['went', 'watched'] })

    const matching = { type: 'matching', prompt: { left: ['go', 'see'], right: ['saw', 'went'] } }
    expect(toAnswer(matching, { pairs: { go: 'went' } })).toBeNull()
    expect(toAnswer(matching, { pairs: { see: 'saw', go: 'went' } })).toEqual({
      pairs: [
        ['go', 'went'],
        ['see', 'saw'],
      ],
    })

    const ordering = { type: 'ordering', prompt: { items: ['home', 'I', 'went'] } }
    expect(toAnswer(ordering, initialDraft(ordering))).toEqual({ sequence: ['home', 'I', 'went'] })
    expect(toAnswer({ type: 'free_text', prompt: {} }, { text: '  ' })).toBeNull()
    expect(toAnswer({ type: 'flashcard', prompt: {} }, { known: false })).toEqual({ known: false })
  })

  it('moves ordering items within bounds', () => {
    expect(move(['a', 'b', 'c'], 0, 1)).toEqual(['b', 'a', 'c'])
    expect(move(['a', 'b', 'c'], 2, -1)).toEqual(['a', 'c', 'b'])
    expect(move(['a', 'b'], 0, -1)).toEqual(['a', 'b'])
  })

  it('formats the expected answer', () => {
    expect(readableAnswer('ordering', { sequence: ['I', 'went', 'home'] })).toBe('I went home')
    expect(readableAnswer('matching', { pairs: [['go', 'went']] })).toBe('go → went')
    expect(readableAnswer('mcq', { choice: 1, text: 'went' })).toBe('went')
    expect(wordCount(' I went  home ')).toBe(3)
  })
})
