import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { login } from './helpers'

// Phase 11 on the mock AI.
// - Bridge P1 -> P2 (DEC-028): Nadia (English B1) met "be going to" in a lesson; the recommended
//   conversation targets it, she uses it, and the use is recorded in her memory (SRS).
// - Level adaptation (§21, DEC-021): Mehdi's last three conversations average 95 %, so a
//   "next level?" proposal waits for him; the level changes only when he confirms.
// Both scenarios change their learner's data: they run in the desktop project only.
test.describe.configure({ timeout: 90_000 })

const SHOTS = process.env.E2E_SHOTS_DIR

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test('a notion seen in a lesson is reused in the recommended conversation', async ({ page }, info) => {
  test.skip(info.project.name.startsWith('mobile'), 'writes the demo learner’s data')
  await login(page, 'nadia')
  await page.getByRole('link', { name: 'Parler' }).first().click()
  const recommended = page.getByRole('region', { name: 'Parler de ses projets' })
  await expect(recommended).toBeVisible()
  await expect(recommended.getByText('Elle te fera réutiliser ce que tu as vu récemment en cours.')).toBeVisible()
  await expect(recommended.getByRole('listitem').filter({ hasText: 'be going to' })).toBeVisible()
  await shot(page, 'p11-bridge')

  await recommended.getByRole('button', { name: 'Commencer' }).click()
  // Starting a conversation takes about 1 s alone but passed 10 s with 4 browsers on the single
  // local API process (KI-031): this wait gets 30 s.
  await expect(page.getByRole('heading', { level: 1, name: 'Parler de ses projets' })).toBeVisible({ timeout: 30_000 })
  await expect(page.getByRole('region', { name: 'Notions vues en cours à réutiliser' })).toBeVisible()
  await page.getByLabel('Ton message').fill('Next summer I am going to visit my aunt in Bejaia.')
  await page.getByRole('button', { name: 'Envoyer' }).click()
  await expect(page.getByText('utilisée correctement')).toBeVisible()
  await page.getByRole('button', { name: 'Terminer la conversation' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Terminer la conversation' }).click()
  await expect(page.getByRole('heading', { name: 'Bilan de la conversation' })).toBeVisible()

  // The use counts as a review of the notion (SRS event from the conversation).
  await page.getByRole('link', { name: 'Réviser' }).first().click()
  await page.getByRole('link', { name: /Voir mes notions/ }).click()
  await page.getByRole('button', { name: 'be going to' }).click()
  await expect(page.getByText(/· conversation/).first()).toBeVisible()
  await expectAccessible(page)
})

test('a level proposal changes the level only once confirmed', async ({ page }, info) => {
  test.skip(info.project.name.startsWith('mobile'), 'writes the demo learner’s data')
  await login(page, 'mehdi')
  const proposal = page.getByRole('region', { name: /Passer au niveau B1 en Anglais/ })
  await expect(proposal).toBeVisible()
  await expect(proposal.getByText(/tes 3 dernières conversations notées, ta moyenne est de 95\s%/)).toBeVisible()
  await expectAccessible(page)
  await shot(page, 'p11-proposal')

  await proposal.getByRole('button', { name: 'Passer en B1' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByText('Le niveau de ta classe ne change pas.', { exact: false })).toBeVisible()
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Passer en B1' }).click()
  await expect(page.getByText('Ton niveau est maintenant B1.')).toBeVisible()
  await expect(proposal).toHaveCount(0)

  await page.goto('/app/languages')
  await expect(page.getByText('Niveau ajusté').first()).toBeVisible()
})
