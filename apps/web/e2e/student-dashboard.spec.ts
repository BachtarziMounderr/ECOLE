import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { login } from './helpers'

// REQ-GEN-007 / REQ-PROG-009 (§45): the learner's home says what to learn, what may be
// forgotten, what to review today and how to use it. Read-only: runs in every project.
test('the learner home answers the four questions of §45', async ({ page }) => {
  await login(page, 'amel')
  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByRole('heading', { level: 2, name: 'Aujourd’hui' })).toBeVisible()
  const english = page.getByRole('region', { name: /Anglais/ })
  for (const step of ['À apprendre', 'Risque d’oubli', 'À réviser aujourd’hui', 'Pour l’utiliser']) {
    await expect(english.getByRole('link', { name: new RegExp(step) })).toBeVisible()
  }
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])

  await english.getByRole('link', { name: /À apprendre/ }).click()
  await expect(page).toHaveURL(/\/app\/learn/)
})
