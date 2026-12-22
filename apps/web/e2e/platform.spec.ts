import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Browser, type Page } from '@playwright/test'
import { demo, DEMO_PASSWORD, freshTotp, lastMailTo, OPS_TOTP_SECRET } from './helpers'

// Staff spaces are desktop-first; one super-admin session for the whole file (TOTP anti-replay).
test.describe.configure({ mode: 'serial' })

let sa: Page
const usedSteps = new Set<number>()
const stamp = Date.now().toString(36)
const schoolName = `Lycée E2E ${stamp}`
const adminEmail = `directeur-${stamp}@example.com`

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

async function newPage(browser: Browser) {
  return (await browser.newContext()).newPage()
}

test.beforeAll(async ({ browser }) => {
  sa = await newPage(browser)
  await sa.goto('/login')
  await sa.getByLabel('E-mail ou identifiant').fill(demo('ops'))
  await sa.getByLabel('Mot de passe', { exact: true }).fill(DEMO_PASSWORD)
  await sa.getByRole('button', { name: 'Se connecter' }).click()
  await expect(sa).toHaveURL(/\/mfa/)
  await sa.getByLabel('Code de vérification').fill(await freshTotp(OPS_TOTP_SECRET, usedSteps))
  await sa.getByRole('button', { name: 'Vérifier' }).click()
  await expect(sa).toHaveURL(/\/platform$/)
})

test.afterAll(async () => {
  await sa.context().close()
})

test('dashboard shows real aggregated figures', async () => {
  await sa.goto('/platform')
  const figure = (label: string) => sa.locator('div', { has: sa.getByText(label, { exact: true }) }).locator('dd').first()
  await expect(figure('Écoles actives')).toHaveText('2')
  await expect(figure('Apprenants autonomes')).not.toHaveText('')
  await expectAccessible(sa)
})

test('create a school, then its administrator, who activates the account', async ({ browser }) => {
  await sa.goto('/platform/schools')
  await expect(sa.getByRole('link', { name: 'École Horizon' })).toBeVisible()
  await expectAccessible(sa)
  await sa.getByRole('button', { name: 'Créer une école' }).click()
  const dialog = sa.getByRole('dialog', { name: 'Créer une école' })
  await dialog.getByLabel('Nom', { exact: true }).fill(schoolName)
  await expect(dialog.getByLabel('Identifiant')).toHaveValue(`lycee-e2e-${stamp}`)
  await dialog.getByLabel(/Anglais/).check()
  await expectAccessible(sa)
  await dialog.getByRole('button', { name: 'Créer une école' }).click()
  await expect(sa.getByRole('heading', { level: 1, name: schoolName })).toBeVisible()

  await sa.getByRole('button', { name: 'Ajouter un administrateur' }).click()
  const add = sa.getByRole('dialog', { name: 'Ajouter un administrateur' })
  await add.getByLabel('Prénom').fill('Walid')
  await add.getByLabel('Nom', { exact: true }).fill('Bensaïd')
  await add.getByLabel('Adresse e-mail').fill(adminEmail)
  await add.getByRole('button', { name: 'Ajouter un administrateur' }).click()
  await expect(sa.getByRole('cell', { name: /Walid Bensaïd/ })).toBeVisible()
  await expect(sa.getByText('En attente d’activation').or(sa.getByText("En attente d'activation"))).toBeVisible()
  await expectAccessible(sa)

  const mail = await lastMailTo(adminEmail)
  const temporary = mail.match(/Mot de passe temporaire\s*:\s*(\S+)/)?.[1] ?? ''
  expect(temporary).toHaveLength(14)
  const admin = await newPage(browser)
  await admin.goto('/login')
  await admin.getByLabel('E-mail ou identifiant').fill(adminEmail)
  await admin.getByLabel('Mot de passe', { exact: true }).fill(temporary)
  await admin.getByRole('button', { name: 'Se connecter' }).click()
  await expect(admin).toHaveURL(/\/first-login/)
  await admin.getByLabel('Nouveau mot de passe').fill('Atlas-Tellien-2031')
  await admin.getByLabel('Confirmer le mot de passe').fill('Atlas-Tellien-2031')
  await admin.getByRole('button', { name: 'Enregistrer et continuer' }).click()
  await expect(admin).toHaveURL(/\/school$/)
  // The new school's home carries its name (title of the administration's home, header band).
  await expect(admin.getByRole('heading', { level: 1, name: schoolName })).toBeVisible()

  // Suspending the school ends the admin's session at once.
  await sa.getByRole('button', { name: "Suspendre l'école" }).click()
  await sa.getByRole('dialog').getByRole('button', { name: "Suspendre l'école" }).click()
  await expect(sa.getByText('Suspendue').first()).toBeVisible()
  await admin.reload()
  await expect(admin).toHaveURL(/\/login/)
  await admin.context().close()
})

test('pedagogy settings are validated and saved', async () => {
  await sa.goto('/platform/settings')
  const pass = sa.getByLabel('Validation d’une leçon').or(sa.getByLabel("Validation d'une leçon"))
  await expect(pass).toHaveValue('70')
  await expectAccessible(sa)
  await pass.fill('40')
  await sa.getByRole('button', { name: 'Enregistrer' }).click()
  await expect(sa.getByText(/La baisse doit rester sous la validation/)).toBeVisible()
  await pass.fill('72')
  await sa.getByRole('button', { name: 'Enregistrer' }).click()
  await expect(sa.getByText('Modifications enregistrées.')).toBeVisible()
  await sa.reload()
  await expect(pass).toHaveValue('72')
  await pass.fill('70')
  await sa.getByRole('button', { name: 'Enregistrer' }).click()
  await expect(sa.getByText('Modifications enregistrées.').first()).toBeVisible()
})

test('languages, levels and audit log', async () => {
  await sa.goto('/platform/languages')
  await expect(sa.getByRole('cell', { name: 'Anglais', exact: true })).toBeVisible()
  await expectAccessible(sa)
  await sa.goto('/platform/audit')
  await sa.getByLabel('Filtrer par action').fill('school.created')
  await expect(sa.getByRole('cell', { name: 'school.created' }).first()).toBeVisible()
  await expectAccessible(sa)
})

test('communication situations and AI control (Phase 10)', async () => {
  await sa.getByRole('link', { name: 'Situations' }).click()
  await expect(sa.getByRole('heading', { level: 1, name: 'Situations de communication' })).toBeVisible()
  await expect(sa.getByRole('cell', { name: /^Raconter son week-end Raconter/ })).toBeVisible()
  await expectAccessible(sa)
  await sa.getByRole('button', { name: 'Modifier : Au restaurant' }).click()
  await expect(sa.getByLabel("Scénario (pour l'IA, en anglais)")).toHaveValue(/waiter/)
  await sa.getByRole('button', { name: 'Annuler' }).click()

  await sa.getByRole('link', { name: 'IA et coûts' }).click()
  await expect(sa.getByRole('heading', { level: 1, name: 'IA et coûts' })).toBeVisible()
  await expect(sa.getByRole('table', { name: 'Consommation par fonction' })).toBeVisible()
  await expectAccessible(sa)
  await sa.getByRole('button', { name: 'Modifier le budget' }).first().click()
  await sa.getByLabel('Budget mensuel (USD)').fill('50')
  await sa.getByRole('button', { name: 'Enregistrer' }).click()
  await expect(sa.getByText('Paramètres IA enregistrés.')).toBeVisible()
  await expect(sa.locator('dd', { hasText: /50[,.]00/ })).toBeVisible()
})
