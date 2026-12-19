import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { login } from './helpers'

// Phase 9 (memorisation): the demo learner Sofiane reviewed two library notions over the last
// two weeks (seed); one is due today. Daily session with recall before reveal, self-rating,
// memory curve, notion list, pause.
test.describe.configure({ timeout: 90_000 })

const SHOTS = process.env.E2E_SHOTS_DIR

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test('a learner reviews today’s notions and manages their memory', async ({ page }, info) => {
  await login(page, 'sofiane')
  if (info.project.name.startsWith('mobile')) {
    // Same demo learner in both projects: the mobile run only checks the overview (read only).
    await page.getByRole('link', { name: 'Réviser' }).first().click()
    await expect(page.getByRole('heading', { level: 1, name: 'Réviser' })).toBeVisible()
    await expect(page.getByRole('img', { name: /Mémoire estimée dans 30 jours/ })).toBeVisible()
    await expectAccessible(page)
    await shot(page, 'p9-review-mobile')
    return
  }
  await page.getByRole('link', { name: 'Réviser' }).first().click()
  await expect(page.getByRole('heading', { level: 1, name: 'Réviser' })).toBeVisible()
  await expect(page.getByText('1 notion à réviser')).toBeVisible()
  await expect(page.getByRole('img', { name: /Mémoire estimée dans 30 jours/ })).toBeVisible()
  await expectAccessible(page)
  await shot(page, 'p9-review')

  await page.getByRole('link', { name: 'Commencer la séance' }).click()
  await expect(page.getByText('will (décision immédiate)')).toBeVisible()
  // Recall first: the answer and the ratings are hidden until the card is turned.
  await expect(page.getByText('Décision prise au moment où l’on parle.')).toHaveCount(0)
  await expect(page.getByRole('button', { name: /^Bien/ })).toHaveCount(0)
  await page.getByRole('button', { name: 'Afficher la réponse' }).click()
  await expect(page.getByText("Décision prise au moment où l'on parle.")).toBeVisible()
  await expectAccessible(page)
  await shot(page, 'p9-card')
  // "À revoir" brings the card back at the end of the session.
  await page.getByRole('button', { name: /^À revoir/ }).click()
  await expect(page.getByText('Encore 1 carte')).toBeVisible()
  await page.getByRole('button', { name: 'Afficher la réponse' }).click()
  await page.keyboard.press('3') // "Bien"
  await expect(page.getByRole('heading', { name: 'Séance terminée' })).toBeVisible()
  await expect(page.getByText('2 révisions enregistrées.', { exact: false })).toBeVisible()
  await page.getByRole('link', { name: 'Retour à Réviser' }).click()
  await expect(page.getByText('Tes révisions du jour sont faites.')).toBeVisible()

  await page.getByRole('link', { name: /Voir mes notions/ }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Mes notions' })).toBeVisible()
  await page.getByRole('button', { name: 'be going to' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByText('Rencontrée dans')).toBeVisible()
  await expect(dialog.getByText('Leçon — Going to for plans')).toBeVisible()
  await expectAccessible(page)
  await shot(page, 'p9-notion')
  await dialog.getByRole('button', { name: 'Mettre en pause' }).click()
  await expect(page.getByText('Notion mise en pause', { exact: false })).toBeVisible()
  await page.keyboard.press('Escape')
  await page.getByLabel('État').selectOption('suspended')
  await expect(page.getByRole('button', { name: 'be going to' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'will (décision immédiate)' })).toHaveCount(0)
})
