import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { login } from './helpers'

// Phase 10 (Parcours 2) on the mock AI: the demo learner Léa (German A2) talks in a situation,
// gets a validated correction, memorises an expression and ends with her result.
test.describe.configure({ timeout: 90_000 })

const SHOTS = process.env.E2E_SHOTS_DIR

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test('a learner holds a conversation and gets corrections', async ({ page }, info) => {
  await login(page, 'lea')
  await page.getByRole('link', { name: 'Parler' }).first().click()
  await expect(page.getByRole('heading', { level: 1, name: 'Parler' })).toBeVisible()
  await expect(page.getByText('Activité recommandée')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Vie quotidienne' })).toBeVisible()
  await expectAccessible(page)
  if (info.project.name.startsWith('mobile')) {
    await shot(page, 'p10-speak-mobile')
    return // same demo learner in both projects: the mobile run is read only
  }
  await shot(page, 'p10-speak')

  await page.getByRole('button', { name: 'Commencer la situation « Se présenter »' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Se présenter' })).toBeVisible()
  await expect(page.getByText('Schön, dich kennenzulernen!')).toBeVisible()
  await page.getByRole('button', { name: 'Mémoriser « Und du? »' }).click()
  await expect(page.getByText('Ajoutée à tes révisions.')).toBeVisible()
  await expect(page.getByText('Dans tes révisions')).toBeVisible()

  await page.getByLabel('Ton message').fill('Ich bin heiße Lea und ich komme aus Oran.')
  await page.getByRole('button', { name: 'Envoyer' }).click()
  await expect(page.getByText('Corrections')).toBeVisible()
  await expect(page.locator('ins', { hasText: 'ich heiße' })).toBeVisible()
  await expect(page.getByLabel('Ton message')).toHaveValue('')
  await page.getByLabel('Ton message').fill('Ich wohne in Oran mit meiner Familie.')
  await page.keyboard.press('Enter')
  await expect(page.getByText('Bravo !')).toBeVisible()
  await expectAccessible(page)
  await shot(page, 'p10-chat')

  await page.getByRole('button', { name: 'Terminer la conversation' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Terminer la conversation' }).click()
  await expect(page.getByRole('heading', { name: 'Bilan de la conversation' })).toBeVisible()
  await expect(page.getByText('50 %', { exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Bilan de la conversation' }).getByText('ich heiße', { exact: true })).toBeVisible()
  await expect(page.getByLabel('Ton message')).toHaveCount(0)
  await expectAccessible(page)
  await shot(page, 'p10-result')

  await page.getByRole('link', { name: 'Retour aux situations' }).click()
  await expect(page.getByRole('table', { name: 'Mes conversations' })).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Se présenter' })).toBeVisible()
})
