import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { login } from './helpers'

// Phase 12: the learner's progress and history (§29), the teachers' and the school's follow-up
// of Parcours 1 (§30, DEC-007). Read-only: runs in every project.
test.describe.configure({ timeout: 90_000 })

const SHOTS = process.env.E2E_SHOTS_DIR

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

async function shot(page: Page, name: string, project: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}-${project}.png`, fullPage: true })
}

test('a learner sees the progress of both paths and the history', async ({ page }, info) => {
  await login(page, 'sofiane')
  await page.getByRole('link', { name: 'Progrès' }).first().click()
  await expect(page.getByRole('heading', { level: 1, name: 'Mes progrès' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Leçons (Parcours 1)' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Conversations (Parcours 2)' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Par compétence' })).toBeVisible()
  await expect(page.getByText('Voir les chiffres en tableau').first()).toBeVisible()
  await expectAccessible(page)
  await shot(page, 'p12-progress', info.project.name)

  await page.getByRole('link', { name: 'Voir l’historique' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Historique' })).toBeVisible()
  await expect(page.locator('main li').first()).toBeVisible()
  const review = page.getByRole('button', { name: 'Révision', exact: true })
  await review.click()
  await expect(review).toHaveAttribute('aria-pressed', 'true')
  // Only reviews remain once the filter is on.
  const labels = await page.locator('main ul li span.text-xs').allTextContents()
  for (const label of labels) expect(label).toMatch(/^Révision/)
  await expectAccessible(page)
  await shot(page, 'p12-history', info.project.name)
})

test('a teacher follows the Parcours 1 results of their class', async ({ page }, info) => {
  await login(page, 'prof.anglais')
  await expect(page.getByRole('heading', { name: 'Suivi des élèves' }).first()).toBeVisible()
  await page.getByRole('link', { name: 'Suivi des élèves' }).first().click()
  await expect(page.getByRole('heading', { level: 1, name: 'Suivi des élèves' })).toBeVisible()
  // Seeded results (app/seeds/follow.py): Inès struggles, Yanis has not started since joining.
  await expect(page.getByRole('link', { name: 'Inès Saadi' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Yanis Cherif' })).toBeVisible()
  await expectAccessible(page)
  await page.locator('main table').first().getByRole('link', { name: 'Anglais B1 — Terminale' }).click()
  await expect(page.getByRole('heading', { name: 'Élèves', exact: true })).toBeVisible()
  await expect(page.getByRole('cell', { name: /Inès Saadi.*Résultats faibles/ })).toBeVisible()
  await expect(page.getByRole('cell', { name: /^Going to for plans/ })).toBeVisible()
  await expect(page.getByText('Les conversations avec l’IA restent privées.')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Réponses libres notées 100\u00a0% par l’IA' })).toBeVisible()
  await expectAccessible(page)
  await shot(page, 'p12-class', info.project.name)

  await page.locator('main table').first().getByRole('link', { name: 'Amel Bouzid' }).click()
  await expect(page.getByRole('heading', { name: 'Évaluations' })).toBeVisible()
  await expect(page.getByRole('cell', { name: /^Going to for plans/ }).first()).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Historique' })).toBeVisible()
  await expectAccessible(page)
  await shot(page, 'p12-student', info.project.name)
})

test('the school administration sees the follow-up of every class', async ({ page }) => {
  await login(page, 'admin.horizon')
  await expect(page.getByRole('heading', { name: 'Suivi des élèves' }).first()).toBeVisible()
  await page.getByRole('link', { name: 'Ouvrir le suivi' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Suivi des élèves' })).toBeVisible()
  await expect(page.locator('main table a').first()).toBeVisible()
  await expectAccessible(page)
})
