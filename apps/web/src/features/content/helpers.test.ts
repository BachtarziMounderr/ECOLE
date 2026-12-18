import { describe, expect, it } from 'vitest'
import { parseVocabulary } from './blocks'
import { moved } from './model'

describe('parseVocabulary', () => {
  it('reads "term | translation | example" lines and skips blank ones', () => {
    expect(parseVocabulary('apple | pomme | An apple a day\n\n  dog|chien  \n| orphan')).toEqual([
      { term: 'apple', translation: 'pomme', example: 'An apple a day' },
      { term: 'dog', translation: 'chien' },
    ])
  })
})

describe('moved', () => {
  it('moves one id up or down without touching the input', () => {
    const ids = ['a', 'b', 'c']
    expect(moved(ids, 1, -1)).toEqual(['b', 'a', 'c'])
    expect(moved(ids, 1, 1)).toEqual(['a', 'c', 'b'])
    expect(ids).toEqual(['a', 'b', 'c'])
  })
})
