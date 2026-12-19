import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { login } from './helpers'

// Phase 13: offline mode (§34) and notifications (§33). Both tests change the demo learners'
// data, so they run in the desktop project only (one browser per account).
test.describe.configure({ timeout: 120_000 })

const SHOTS = process.env.E2E_SHOTS_DIR

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

async function answerFirstExercise(page: Page) {
  const card = page.locator('main article').first()
  const radios = card.getByRole('radio')
  if (await radios.count()) {
    await radios.first().check()
    return
  }
  const selects = card.getByRole('combobox')
  for (let i = 0; i < (await selects.count()); i += 1) await selects.nth(i).selectOption({ index: 1 })
  const boxes = card.getByRole('textbox')
  for (let i = 0; i < (await boxes.count()); i += 1) await boxes.nth(i).fill('went')
}

test('offline reviews and exercises are sent when the connection comes back', async ({ page, context }, info) => {
  test.skip(info.project.name !== 'desktop-chromium', 'changes the demo learner (desktop only)')
  await login(page, 'amel')
  await expect(page).toHaveURL(/\/app/)
  await page.getByRole('link', { name: 'En ligne' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Hors ligne' })).toBeVisible()
  await page.getByRole('button', { name: 'Télécharger' }).first().click()
  await expect(page.getByText('Téléchargé', { exact: true }).first()).toBeVisible()
  await expectAccessible(page)

  // The service worker serves the app shell once it controls the page.
  await page.evaluate('navigator.serviceWorker.ready.then(() => true)')
  await page.reload()
  await expect(page.getByRole('heading', { level: 1, name: 'Hors ligne' })).toBeVisible()

  await context.setOffline(true)
  await page.reload()
  await expect(page.getByRole('heading', { level: 1, name: 'Hors ligne' })).toBeVisible()
  await expect(page.getByText(/Vous êtes hors ligne\./)).toBeVisible()
  // Pages that need the server say so instead of failing.
  const nav = page.getByRole('navigation', { name: 'Navigation principale' }).first()
  await expect(nav.locator('[aria-disabled="true"]', { hasText: 'Apprendre' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Mettre à jour' }).first()).toBeDisabled()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/p13-offline.png`, fullPage: true })

  await page.getByRole('link', { name: 'Réviser hors ligne' }).first().click()
  await page.getByRole('button', { name: 'Afficher la réponse' }).click()
  await page.getByRole('button', { name: /^Bien/ }).click()
  await expect(page.getByRole('link', { name: 'Hors ligne, 1 résultat en attente' })).toBeVisible()

  await page.goto('/app/offline').catch(() => undefined)
  await expect(page.getByRole('heading', { level: 1, name: 'Hors ligne' })).toBeVisible()
  await page.getByRole('heading', { name: 'Leçons disponibles' }).first().locator('xpath=..').getByRole('link').first().click()
  await answerFirstExercise(page)
  await page.getByRole('button', { name: 'Enregistrer ma réponse' }).first().click()
  await expect(page.getByText(/Réponse enregistrée/)).toBeVisible()
  await expect(page.getByRole('link', { name: 'Hors ligne, 2 résultats en attente' })).toBeVisible()

  // Back online: the queue is sent on its own, the server's correction is shown.
  await context.setOffline(false)
  await expect(page.getByRole('link', { name: 'En ligne' })).toBeVisible({ timeout: 30_000 })
  await page.getByRole('link', { name: 'En ligne' }).click()
  await expect(page.getByText('Tout est synchronisé.')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Corrections reçues' })).toBeVisible()
  await expectAccessible(page)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/p13-synced.png`, fullPage: true })
})

test('the notification centre and its settings', async ({ page, context }, info) => {
  test.skip(info.project.name !== 'desktop-chromium', 'changes the demo learner (desktop only)')
  // Headless Chromium blocks notifications by default (the page then says so).
  await context.grantPermissions(['notifications'], { origin: new URL(info.project.use.baseURL ?? 'http://localhost:8088').origin })
  await login(page, 'lea')
  await expect(page).toHaveURL(/\/app/)
  await page.getByRole('link', { name: /Notifications\s?: 1 non lue/ }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Notifications' })).toBeVisible()
  await expect(page.getByText('Révisez aussi sans connexion')).toBeVisible()
  await expectAccessible(page)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/p13-notifications.png`, fullPage: true })

  await page.getByRole('button', { name: 'Tout marquer comme lu' }).click()
  await expect(page.getByRole('link', { name: 'Notifications', exact: true })).toBeVisible()

  await page.getByLabel('Heure du rappel').selectOption('07:30')
  await page.getByRole('button', { name: 'Enregistrer' }).click()
  await expect(page.getByText('Préférences enregistrées.')).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('Heure du rappel')).toHaveValue('07:30')
  // Push on this device is offered, never forced (permission asked only on click).
  // Headless Chromium may report notifications as blocked even when granted: the page then says so.
  await expect(page.getByRole('button', { name: 'Activer sur cet appareil' }).or(page.getByText(/Les notifications sont bloquées/))).toBeVisible()

  // The link of a notification opens its page.
  await page.getByRole('button', { name: 'Ouvrir' }).first().click()
  await expect(page.getByRole('heading', { level: 1, name: 'Hors ligne' })).toBeVisible()
})
