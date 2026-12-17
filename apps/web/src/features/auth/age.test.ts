import { describe, expect, it } from 'vitest'
import { ageOn } from './age'

describe('ageOn', () => {
  const today = new Date(2026, 11, 17) // 17 Dec 2026
  it('counts full years only', () => {
    expect(ageOn('2007-12-17', today)).toBe(19)
    expect(ageOn('2007-12-18', today)).toBe(18)
  })
  it('rejects empty or invalid input', () => {
    expect(ageOn('', today)).toBeNull()
    expect(ageOn('not-a-date', today)).toBeNull()
  })
})
