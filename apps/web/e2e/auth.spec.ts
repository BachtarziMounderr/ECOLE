import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { demo, lastMailTo, login, logout, totp } from './helpers'

const SHOTS = process.env.E2E_SHOTS_DIR
async function shot(page: Page, name: string, info: { project: { name: string } }) {
  if (SHOTS && info.project.name === 'desktop-chromium') await page.screenshot({ path: `${SHOTS}/p7-${name}.png`, fullPage: true })
}

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

test('login page is accessible in light and dark themes', async ({ page }) => {
  await page.goto('/login')
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Passer en thème sombre' }).click()
  await expect(page.locator('html')).toHaveClass(/dark/)
  await expectAccessible(page)
})

test('wrong password shows a clear error and keeps the user on the login page', async ({ page }) => {
  await login(page, 'rania', 'Definitely-Wrong-1')
  await expect(page.getByRole('alert')).toContainText('Identifiant ou mot de passe incorrect')
  await expect(page).toHaveURL(/\/login/)
})

test('a student lands in the student space, sees their schools, and can log out', async ({ page }) => {
  await login(page, 'ines')
  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Bonjour Inès' })).toBeVisible()
  await expect(page.getByText('Tes écoles : École Horizon, Institut Tassili')).toBeVisible()
  // Every entry of the student space is delivered (Phase 12): no disabled entry left.
  const nav = page.getByRole('navigation', { name: 'Navigation principale' }).filter({ visible: true })
  await expect(nav.getByRole('link', { name: 'Progrès' })).toBeVisible()
  await expect(nav.locator('[aria-disabled="true"]')).toHaveCount(0)
  await expect(nav.getByRole('link', { name: 'Parler' })).toBeVisible()
  await expect(nav.getByRole('link', { name: 'Apprendre' })).toBeVisible()
  await expectAccessible(page)
  // Role guard: a student cannot open another space.
  await page.goto('/school')
  await expect(page).toHaveURL(/\/app$/)
  await logout(page)
  await expect(page.getByRole('status')).toContainText('Vous êtes déconnecté')
  await page.goto('/app')
  await expect(page).toHaveURL(/\/login/)
})

for (const [key, path, heading] of [
  ['prof.anglais', '/teach', 'Bonjour Samir'],
  // The administration's home is titled with the school's name (school appearance, 2026-12-22).
  ['admin.tassili', '/school', 'Institut Tassili'],
] as const) {
  test(`${key} lands in ${path}`, async ({ page }) => {
    await login(page, key)
    await expect(page).toHaveURL(new RegExp(`${path}$`))
    await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible()
    await expectAccessible(page)
    await page.goto('/app')
    await expect(page).toHaveURL(new RegExp(`${path}$`))
  })
}

test('super-admin must set up TOTP, keeps recovery codes, then reaches the platform', async ({ page }, info) => {
  test.skip(info.project.name !== 'desktop-chromium', 'one MFA enrolment per seeded account')
  test.setTimeout(90_000) // waits for the next TOTP step (anti-replay)
  await login(page, 'superadmin')
  await expect(page).toHaveURL(/\/mfa\?setup=true/)
  await expect(page.getByRole('img', { name: /QR code/ })).toBeVisible()
  await expectAccessible(page)
  await page.getByText('Saisie manuelle de la clé').click()
  const secret = (await page.locator('details code').textContent())?.trim() ?? ''
  await page.getByLabel('Code de vérification').fill(totp(secret))
  await page.getByRole('button', { name: 'Activer' }).click()
  await expect(page.getByRole('heading', { name: 'Vos codes de secours' })).toBeVisible()
  await expect(page.locator('ul li')).toHaveCount(10)
  await page.getByRole('button', { name: /J'ai conservé mes codes/ }).click()
  await expect(page).toHaveURL(/\/platform$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Bonjour Nadia' })).toBeVisible()
  await logout(page)

  // Next login: password, then a fresh TOTP code (the previous step cannot be replayed).
  await login(page, 'superadmin')
  await expect(page).toHaveURL(/\/mfa/)
  await page.waitForTimeout(31_000 - (Date.now() % 30_000))
  await page.getByLabel('Code de vérification').fill(totp(secret))
  await page.getByRole('button', { name: 'Vérifier' }).click()
  await expect(page).toHaveURL(/\/platform$/)
})

test('autonomous signup → e-mail confirmation → first login', async ({ page }, info) => {
  const email = `e2e-${info.project.name}-${Date.now()}@example.com`
  await page.goto('/signup')
  await page.getByLabel('Prénom').fill('Malik')
  await page.getByLabel('Nom', { exact: true }).fill('Zerrouki')
  await page.getByLabel('Adresse e-mail').fill(email)
  await page.getByLabel('Mot de passe', { exact: true }).fill('Grenade-Oasis-4417')
  await page.getByLabel('Confirmer le mot de passe').fill('Grenade-Oasis-4417')
  await page.getByLabel('Date de naissance').fill('2000-05-14')
  await page.getByLabel(/J'accepte les conditions/).check()
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Créer mon compte' }).click()
  await expect(page.getByRole('heading', { name: 'Vérifiez votre boîte mail' })).toBeVisible()

  const mail = await lastMailTo(email)
  const link = new URL(mail.match(/https?:\/\/\S+\/verify-email\?token=[\w-]+/)?.[0] ?? 'http://x/missing')
  expect(link.pathname).toBe('/verify-email')
  await page.goto(link.pathname + link.search)
  await expect(page).toHaveURL(/\/login\?notice=verified/)
  await page.getByLabel('E-mail ou identifiant').fill(email)
  await page.getByLabel('Mot de passe', { exact: true }).fill('Grenade-Oasis-4417')
  await page.getByRole('button', { name: 'Se connecter' }).click()

  // Onboarding (§26): languages and paths, then the level of each (§19, §20).
  await expect(page).toHaveURL(/\/app\/onboarding$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Bienvenue sur Lingua AI' })).toBeVisible()
  await page.getByRole('checkbox', { name: /Allemand/ }).check()
  await page.getByRole('checkbox', { name: /Anglais/ }).check()
  await expectAccessible(page)
  await shot(page, '1-onboarding', info)
  await page.getByRole('button', { name: 'Continuer' }).click()
  const german = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'Allemand' }) })
  await german.getByRole('button', { name: 'Je suis débutant complet (A1)' }).click()
  await expect(german.getByText('Débutant complet')).toBeVisible()
  await expectAccessible(page)
  await shot(page, '2-levels', info)

  // English: the adaptive test, answered at random until it estimates a level.
  const english = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'Anglais' }) })
  await english.getByRole('link', { name: 'Passer le test de niveau' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Test de niveau — Anglais' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Je suis débutant complet (A1)' })).toBeVisible()
  await expect(page.getByText('Étape 1 sur 5 au plus')).toBeVisible()
  await expectAccessible(page)
  await shot(page, '3-test', info)
  const submit = page.getByRole('button', { name: 'Valider cette étape' })
  for (let block = 0; block < 5 && (await submit.isVisible()); block++) {
    for (const question of await page.getByRole('list').last().getByRole('listitem').all()) {
      const radio = question.getByRole('radio').first()
      if (await radio.count()) await radio.check()
      for (const input of await question.getByRole('textbox').all()) await input.fill('x')
    }
    await submit.click()
    await expect(page.getByText(`Étape ${block + 2} sur 5 au plus`).or(page.getByText('Niveau estimé'))).toBeVisible()
  }
  await expect(page.getByRole('heading', { name: 'Résultat — Anglais' })).toBeVisible()
  await expect(page.getByText(/Votre niveau est maintenant (A1|A2|B1|B2|C1)/)).toBeVisible()
  await expectAccessible(page)
  await shot(page, '4-result', info)
  await page.getByRole('link', { name: 'Aller à mon espace' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Bonjour Malik' })).toBeVisible()
  await expect(page.getByText('Tu apprends en autonomie.')).toBeVisible()
  const languages = page.getByRole('region', { name: 'Mes langues' }).getByRole('listitem')
  await expect(languages.filter({ hasText: 'Allemand' }).getByText('A1')).toBeVisible()

  // My languages: each one with its level and paths; a stopped language can be resumed.
  await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('link', { name: 'Mes langues' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Mes langues' })).toBeVisible()
  // German A1: the platform library has a course at that level (DEC-009).
  await expect(german.getByText(/1 cours de la bibliothèque/)).toBeVisible()
  await expectAccessible(page)
  await shot(page, '5-languages', info)
  await german.getByRole('button', { name: 'Voir mes cours' }).click()
  await expect(page.getByRole('heading', { name: 'Sich vorstellen — se présenter' })).toBeVisible()
  await expect(page.getByText('Bibliothèque Lingua AI').first()).toBeVisible()
  await page.goBack()
  await german.getByRole('button', { name: 'Arrêter cette langue' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Arrêter cette langue' }).click()
  await expect(page.getByRole('heading', { name: 'Allemand' })).toHaveCount(0)
  await page.getByLabel('Langue', { exact: true }).selectOption({ label: 'Allemand (reprendre)' })
  await page.getByRole('button', { name: 'Ajouter la langue' }).click()
  await expect(german.getByText('Débutant complet')).toBeVisible()
})

test('a minor must have guardian consent to sign up', async ({ page }) => {
  await page.goto('/signup')
  await page.getByLabel('Date de naissance').fill('2012-03-01')
  await expect(page.getByText(/moins de 19 ans/)).toBeVisible()
  await page.getByRole('button', { name: 'Créer mon compte' }).click()
  await expect(page.getByText("L'accord d'un représentant légal est requis")).toBeVisible()
})

test('forgot password always answers the same way', async ({ page }) => {
  await page.goto('/forgot-password')
  await page.getByLabel('Adresse e-mail').fill(demo('nobody'))
  await page.getByRole('button', { name: 'Envoyer le lien' }).click()
  await expect(page.getByRole('status')).toContainText('Si un compte correspond')
})
