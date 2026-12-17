import i18n from 'i18next'
import { beforeAll, describe, expect, it } from 'vitest'
import '@/lib/i18n'
import { ApiError } from './api'
import { errorMessage } from './errors'

describe('errorMessage', () => {
  beforeAll(async () => {
    await i18n.changeLanguage('fr')
  })
  const t = i18n.t.bind(i18n)
  it('prefers the server detail (already localized)', () => {
    const err = new ApiError({ status: 401, code: 'invalid_credentials', detail: 'Identifiant incorrect.' })
    expect(errorMessage(err, t)).toBe('Identifiant incorrect.')
  })
  it('translates password policy codes', () => {
    const err = new ApiError({
      status: 422,
      code: 'weak_password',
      detail: 'x',
      errors: [{ field: 'password', code: 'password_too_common', message: '' }],
    })
    expect(errorMessage(err, t)).toMatch(/trop courant/)
  })
  it('explains network failures', () => {
    expect(errorMessage(new TypeError('Failed to fetch'), t)).toMatch(/serveur/)
  })
})
