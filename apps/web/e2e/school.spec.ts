import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Browser, type Page } from '@playwright/test'
import { lastMailTo, login } from './helpers'

const stamp = Date.now().toString(36)
// Multi-actor journeys (two accounts, Argon2, accessibility audits): more than the default 30 s.
test.describe.configure({ timeout: 90_000 })

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

async function newPage(browser: Browser) {
  return (await browser.newContext()).newPage()
}

/** First login with the temporary password received by e-mail (§24). */
async function activate(page: Page, email: string, password: string) {
  const mail = await lastMailTo(email)
  const temporary = mail.match(/Mot de passe temporaire\s*:\s*(\S+)/)?.[1] ?? ''
  expect(temporary).not.toBe('')
  await page.goto('/login')
  await page.getByLabel('E-mail ou identifiant').fill(email)
  await page.getByLabel('Mot de passe', { exact: true }).fill(temporary)
  await page.getByRole('button', { name: 'Se connecter' }).click()
  await expect(page).toHaveURL(/\/first-login/)
  await page.getByLabel('Nouveau mot de passe').fill(password)
  await page.getByLabel('Confirmer le mot de passe').fill(password)
  await page.getByRole('button', { name: 'Enregistrer et continuer' }).click()
}

test('the school admin adds a student, who activates the account and sees the class', async ({ page, browser }) => {
  const email = `nour-${stamp}@example.com`
  await login(page, 'admin.horizon')
  await expect(page).toHaveURL(/\/school$/)
  await expect(page.getByText('Élèves inscrits')).toBeVisible()
  await expectAccessible(page)

  await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('link', { name: 'Élèves', exact: true }).click()
  await expect(page.getByRole('link', { name: /Amel/ }).first()).toBeVisible()
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Ajouter un élève' }).click()
  const dialog = page.getByRole('dialog', { name: 'Ajouter un élève' })
  await dialog.getByLabel('Prénom').fill('Nour')
  await dialog.getByLabel('Nom', { exact: true }).fill('Hamdi')
  await dialog.getByLabel('Adresse e-mail').fill(email)
  await dialog.getByLabel('Classe').selectOption({ label: 'Anglais B1 — Terminale (B1)' })
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Ajouter un élève' }).click()
  await expect(page.getByText(/Élève ajouté/)).toBeVisible()
  await expect(page.getByRole('link', { name: 'Nour Hamdi' })).toBeVisible()

  const student = await newPage(browser)
  await activate(student, email, 'Cedre-Lumineux-2044')
  await expect(student).toHaveURL(/\/app$/)
  await expect(student.getByText('Anglais B1 — Terminale')).toBeVisible()
  await student.context().close()
})

test('CSV import: report, confirmation, accounts created by the worker', async ({ page }) => {
  await login(page, 'admin.horizon')
  await expect(page).toHaveURL(/\/school$/)
  await page.goto('/school/imports')
  await expectAccessible(page)
  const csv = [
    'email;first_name;last_name;class;level',
    `karim-${stamp}@example.com;Karim;Saadi;Anglais B1 — Terminale;B1`,
    `pas-un-email;Faux;Contact;Classe inconnue;Z9`,
  ].join('\n')
  await page.locator('input[type=file]').setInputFiles({ name: 'eleves.csv', mimeType: 'text/csv', buffer: Buffer.from(csv, 'utf-8') })
  await expect(page.getByRole('heading', { name: 'Vérification de eleves.csv' })).toBeVisible()
  await expect(page.getByText('À corriger').first()).toBeVisible()
  await expect(page.getByText('Adresse e-mail invalide.')).toBeVisible()
  await expectAccessible(page)
  const confirm = page.getByRole('button', { name: /Confirmer l'import|Confirmer l’import/ })
  await expect(confirm).toBeDisabled()
  await page.getByLabel(/Importer seulement la ligne valide/).check()
  await expect(confirm).toBeDisabled() // parental consent not attested yet (DEC-040)
  await page.getByLabel(/accord des représentants légaux/).check()
  await confirm.click()
  await expect(page.getByText(/Import terminé\s:\s1 compte/)).toBeVisible({ timeout: 20_000 })
  const mail = await lastMailTo(`karim-${stamp}@example.com`)
  expect(mail).toMatch(/Mot de passe temporaire/)
})

test('invitation code: a new learner joins the class, an invalid code is refused', async ({ page, browser }) => {
  await login(page, 'admin.horizon')
  await expect(page).toHaveURL(/\/school$/)
  await page.goto('/school/invitations')
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Créer un code' }).click()
  const dialog = page.getByRole('dialog', { name: 'Créer un code' })
  await dialog.getByLabel('Classe').selectOption({ label: 'Allemand A1 — Débutants (A1)' })
  await dialog.getByLabel("Nombre maximal d'élèves").or(dialog.getByLabel('Nombre maximal d’élèves')).fill('5')
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Créer un code' }).click()
  const toast = page.getByText(/Code [A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4} créé/)
  await expect(toast).toBeVisible()
  const code = (await toast.textContent())?.match(/[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}/)?.[0] ?? ''

  const learner = await newPage(browser)
  await learner.goto('/join?code=NOPE-NOPE-NOPE')
  await expect(learner.getByText("Ce code n'est pas valide", { exact: false }).or(learner.getByText('Ce code n’est pas valide', { exact: false }))).toBeVisible()
  await expectAccessible(learner)

  const email = `lina-${stamp}@example.com`
  await learner.goto(`/join?code=${code.toLowerCase()}`)
  await expect(learner.getByRole('heading', { name: 'Rejoindre Allemand A1 — Débutants' })).toBeVisible()
  await expectAccessible(learner)
  await learner.getByLabel('Prénom').fill('Lina')
  await learner.getByLabel('Nom', { exact: true }).fill('Mansouri')
  await learner.getByLabel('Adresse e-mail').fill(email)
  await learner.getByLabel('Mot de passe', { exact: true }).fill('Violet-Harbour-Kite-93')
  await learner.getByLabel('Confirmer le mot de passe').fill('Violet-Harbour-Kite-93')
  await learner.getByLabel('Date de naissance').fill('2001-03-14')
  await learner.getByLabel(/conditions/).check()
  await learner.getByRole('button', { name: 'Créer mon compte et rejoindre la classe' }).click()
  await expect(learner.getByText(/Ton compte est créé/)).toBeVisible()

  const mail = await lastMailTo(email)
  const link = mail.match(/https?:\/\/\S+\/verify-email\?token=[\w-]+/)?.[0] ?? ''
  await learner.goto(new URL(link).pathname + new URL(link).search)
  await expect(learner).toHaveURL(/\/login\?notice=verified/)
  await learner.getByLabel('E-mail ou identifiant').fill(email)
  await learner.getByLabel('Mot de passe', { exact: true }).fill('Violet-Harbour-Kite-93')
  await learner.getByRole('button', { name: 'Se connecter' }).click()
  await expect(learner).toHaveURL(/\/app$/)
  await expect(learner.getByText('Allemand A1 — Débutants').first()).toBeVisible()
  await learner.context().close()

  await page.reload()
  await expect(page.getByRole('row', { name: new RegExp(code) }).getByText('1 / 5')).toBeVisible()
})

test('teachers only get the tools delegated to them', async ({ browser }) => {
  const english = await newPage(browser)
  await login(english, 'prof.anglais')
  await expect(english).toHaveURL(/\/teach$/)
  const nav = english.getByRole('navigation', { name: 'Navigation principale' })
  await expect(nav.getByRole('link', { name: "Codes d'invitation" })).toBeVisible()
  await expect(nav.getByRole('link', { name: 'Import CSV' })).toHaveCount(0)
  await expect(english.getByRole('heading', { name: 'Anglais B1 — Terminale' })).toBeVisible()
  await expectAccessible(english)
  await english.context().close()

  // Without students.invite: invitations only for the classes the teacher opens (DEC-084).
  const german = await newPage(browser)
  await login(german, 'prof.allemand')
  await expect(german).toHaveURL(/\/teach$/)
  await german.getByRole('navigation', { name: 'Navigation principale' }).getByRole('link', { name: "Codes d'invitation" }).click()
  await expect(german).toHaveURL(/\/teach\/invitations$/)
  await expect(german.getByRole('heading', { level: 1, name: "Codes d'invitation" })).toBeVisible()
  // The class assigned by the school is not theirs to invite to (the course test may add one of their own).
  await expect(german.getByRole('cell', { name: /Allemand A1 — Débutants/ })).toHaveCount(0)
  await german.context().close()
})

test('a teacher creates a course, shares its link, and the new learner sees it in « Mes cours »', async ({ page, browser }) => {
  const name = `Allemand du soir ${stamp}`
  await login(page, 'prof.allemand')
  await expect(page).toHaveURL(/\/teach$/)
  await page.getByRole('button', { name: 'Créer un cours' }).first().click()
  const dialog = page.getByRole('dialog', { name: 'Créer un cours' })
  await dialog.getByLabel('Nom du cours').fill(name)
  await dialog.getByLabel('Langue').selectOption({ label: 'Allemand' })
  await dialog.getByLabel('Niveau visé').selectOption('A2')
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Créer le cours' }).click()
  const ready = page.getByRole('dialog', { name: `« ${name} » est prêt` })
  await expect(ready).toBeVisible()
  const link = await ready.getByLabel('Lien à envoyer à vos élèves').inputValue()
  expect(link).toMatch(/\/join\?code=[A-Z0-9-]+$/)
  await expectAccessible(page)
  await ready.getByRole('button', { name: 'Fermer' }).first().click()
  await expect(page.getByRole('heading', { name })).toBeVisible()

  const learner = await newPage(browser)
  const email = `sami-${stamp}@example.com`
  await learner.goto(new URL(link).pathname + new URL(link).search)
  await expect(learner.getByRole('heading', { name: `Rejoindre ${name}` })).toBeVisible()
  await learner.getByLabel('Prénom').fill('Sami')
  await learner.getByLabel('Nom', { exact: true }).fill('Haddad')
  await learner.getByLabel('Adresse e-mail').fill(email)
  await learner.getByLabel('Mot de passe', { exact: true }).fill('Violet-Harbour-Kite-93')
  await learner.getByLabel('Confirmer le mot de passe').fill('Violet-Harbour-Kite-93')
  await learner.getByLabel('Date de naissance').fill('2001-03-14')
  await learner.getByLabel(/conditions/).check()
  await learner.getByRole('button', { name: 'Créer mon compte et rejoindre la classe' }).click()
  await expect(learner.getByText(/Ton compte est créé/)).toBeVisible()
  const mail = await lastMailTo(email)
  const verify = mail.match(/https?:\/\/\S+\/verify-email\?token=[\w-]+/)?.[0] ?? ''
  await learner.goto(new URL(verify).pathname + new URL(verify).search)
  await learner.getByLabel('E-mail ou identifiant').fill(email)
  await learner.getByLabel('Mot de passe', { exact: true }).fill('Violet-Harbour-Kite-93')
  await learner.getByRole('button', { name: 'Se connecter' }).click()
  await expect(learner).toHaveURL(/\/app$/)

  await learner.getByRole('navigation', { name: 'Navigation principale' }).getByRole('link', { name: 'Mes cours' }).click()
  await expect(learner).toHaveURL(/\/app\/learn$/)
  const card = learner.getByRole('listitem').filter({ has: learner.getByRole('heading', { name }) })
  await expect(card).toBeVisible()
  // The course is still a draft: the class shows, and says the lessons are being prepared.
  await expect(card.getByText('Ton professeur prépare les leçons de ce cours', { exact: false })).toBeVisible()
  await expectAccessible(learner)
  await learner.context().close()
})
