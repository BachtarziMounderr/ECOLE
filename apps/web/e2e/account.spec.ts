import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { lastMailTo, login } from './helpers'

// Phase 14: account settings (REQ-AUTH-011) and account deletion (REQ-PRIV-004, DEC-053).
// Desktop only: one test changes a demo teacher, the other deletes the account it creates.
test.describe.configure({ timeout: 120_000 })

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

test('a teacher edits the profile, checks the password rule and signs out the other devices', async ({ page }, info) => {
  test.skip(info.project.name !== 'desktop-chromium', 'changes a demo teacher (desktop only)')
  await login(page, 'prof.tassili')
  await expect(page).toHaveURL(/\/teach/)
  await page.getByRole('link', { name: /Yacine Rahmani/ }).click()
  await expect(page).toHaveURL(/\/teach\/account$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Mon compte' })).toBeVisible()
  await expect(page.getByLabel('Langue de l\'interface')).toBeDisabled()
  await expectAccessible(page)

  await page.getByLabel('Fuseau horaire').selectOption('Europe/Paris')
  await page.getByRole('button', { name: 'Enregistrer' }).click()
  await expect(page.getByText('Enregistré')).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('Fuseau horaire')).toHaveValue('Europe/Paris')
  await page.getByLabel('Fuseau horaire').selectOption('Africa/Algiers')
  await page.getByRole('button', { name: 'Enregistrer' }).click()
  await expect(page.getByText('Enregistré')).toBeVisible()

  // The current password is required: a wrong one is refused by the server.
  await page.getByLabel('Mot de passe actuel').fill('not-the-password')
  await page.getByLabel('Nouveau mot de passe', { exact: true }).fill('Grenade-Oasis-4417')
  await page.getByLabel('Confirmer le nouveau mot de passe').fill('Grenade-Oasis-4417')
  await page.getByRole('button', { name: 'Changer le mot de passe' }).click()
  await expect(page.getByRole('alert').filter({ hasText: /mot de passe|identifiants/i })).toBeVisible()

  await page.getByRole('button', { name: 'Déconnecter mes autres appareils' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Déconnecter mes autres appareils' }).click()
  await expect(page.getByText('Vos autres appareils sont déconnectés.')).toBeVisible()
  // This device stays signed in.
  await page.reload()
  await expect(page.getByRole('heading', { level: 1, name: 'Mon compte' })).toBeVisible()
})

test('a learner deletes their account with their password', async ({ page }, info) => {
  test.skip(info.project.name !== 'desktop-chromium', 'creates and deletes an account (desktop only)')
  const email = `e2e-delete-${Date.now()}@example.com`
  const password = 'Grenade-Oasis-4417'
  await page.goto('/signup')
  await page.getByLabel('Prénom').fill('Malik')
  await page.getByLabel('Nom', { exact: true }).fill('Zerrouki')
  await page.getByLabel('Adresse e-mail').fill(email)
  await page.getByLabel('Mot de passe', { exact: true }).fill(password)
  await page.getByLabel('Confirmer le mot de passe').fill(password)
  await page.getByLabel('Date de naissance').fill('2000-05-14')
  await page.getByLabel(/J'accepte les conditions/).check()
  await page.getByRole('button', { name: 'Créer mon compte' }).click()
  await expect(page.getByRole('heading', { name: 'Vérifiez votre boîte mail' })).toBeVisible()
  const mail = await lastMailTo(email)
  const link = new URL(mail.match(/https?:\/\/\S+\/verify-email\?token=[\w-]+/)?.[0] ?? 'http://x/missing')
  await page.goto(link.pathname + link.search)
  await expect(page).toHaveURL(/\/login\?notice=verified/)
  await page.getByLabel('E-mail ou identifiant').fill(email)
  await page.getByLabel('Mot de passe', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Se connecter' }).click()
  await expect(page).toHaveURL(/\/app/)

  await page.goto('/app/account')
  await expect(page.getByRole('heading', { level: 1, name: 'Mon compte' })).toBeVisible()
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Supprimer mon compte' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: 'Supprimer définitivement' })).toBeDisabled()
  await dialog.getByLabel('Mot de passe', { exact: true }).fill('not-the-password')
  await dialog.getByRole('button', { name: 'Supprimer définitivement' }).click()
  await expect(dialog.getByRole('alert')).toBeVisible()
  await expectAccessible(page)
  await dialog.getByLabel('Mot de passe', { exact: true }).fill(password)
  await dialog.getByRole('button', { name: 'Supprimer définitivement' }).click()
  await expect(page).toHaveURL(/\/login\?notice=accountDeleted/)
  await expect(page.getByText('Votre compte a été supprimé.')).toBeVisible()

  // The identity is gone: the old credentials no longer open anything.
  await page.getByLabel('E-mail ou identifiant').fill(email)
  await page.getByLabel('Mot de passe', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Se connecter' }).click()
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page).toHaveURL(/\/login/)
})
