import { describe, expect, it } from 'vitest'
import type { Me } from '@/features/auth/session'
import { applySchoolTheme, themeFor, themeVariables } from './school-theme'

function me(over: Partial<Me>): Me {
  return {
    id: 'u',
    role: 'student',
    email: '',
    username: null,
    first_name: 'A',
    last_name: 'B',
    school: null,
    memberships: [],
    ui_locale: 'fr',
    timezone: 'Africa/Algiers',
    must_change_password: false,
    mfa_enabled: false,
    permissions: [],
    ...over,
  } as Me
}

const horizon = { accent: 'bordeaux', photo: 'classroom' } as const

describe('themeFor', () => {
  it('follows the school of a staff member', () => {
    const theme = themeFor(me({ role: 'teacher', school: { id: 's', name: 'École Horizon', appearance: horizon } }))
    expect(theme).toEqual({ name: 'École Horizon', appearance: horizon })
  })

  it('follows the only school of a learner', () => {
    const theme = themeFor(me({ memberships: [{ school_id: 's', school_name: 'École Horizon', appearance: horizon }] }))
    expect(theme.appearance).toEqual(horizon)
  })

  it('keeps the neutral look for an autonomous learner or several schools', () => {
    expect(themeFor(me({})).name).toBeNull()
    const two = me({
      memberships: [
        { school_id: 'a', school_name: 'A', appearance: horizon },
        { school_id: 'b', school_name: 'B', appearance: { accent: 'sapin', photo: 'desk' } },
      ],
    })
    expect(themeFor(two)).toEqual({ name: null, appearance: { accent: 'petrole', photo: 'library' } })
  })
})

describe('themeVariables', () => {
  it('turns the school keys into CSS variables', () => {
    const vars = themeVariables({ name: 'École Horizon', appearance: horizon })
    expect(vars['--school-accent']).toBe('#7A2638')
    expect(vars['--primary-light']).toBe('122 38 56')
    expect(vars['--primary-dark']).toBe('195 157 165')
    expect(vars['--school-photo']).toBe('url("/images/hero-teacher.webp")')
    expect(vars['--school-name']).toBe('"École Horizon"')
  })

  it('applies the variables to the root and removes them afterwards', () => {
    const root = document.createElement('div')
    const undo = applySchoolTheme({ name: null, appearance: { accent: 'sapin', photo: 'desk' } }, root)
    expect(root.style.getPropertyValue('--school-accent')).toBe('#1F5A3A')
    expect(root.style.getPropertyValue('--school-name')).toBe('"Lingua AI"')
    undo()
    expect(root.style.getPropertyValue('--school-accent')).toBe('')
  })
})
