import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { login } from './helpers'

const stamp = Date.now().toString(36)
// Authoring journey with a background PDF read and an AI job: more than the default 30 s.
test.describe.configure({ timeout: 120_000 })

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

/** A one-page PDF whose text the server can read (built by hand: no PDF library in the browser tests). */
function makePdf(text: string): Buffer {
  const content = `BT /F1 14 Tf 40 760 Td (${text.replace(/[()\\]/g, '\\$&')}) Tj ET`
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
  ]
  let pdf = '%PDF-1.4\n'
  const offsets: number[] = []
  objects.forEach((body, i) => {
    offsets.push(pdf.length)
    pdf += `${i + 1} 0 obj\n${body}\nendobj\n`
  })
  const xref = pdf.length
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`
  pdf += offsets.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`
  return Buffer.from(pdf, 'latin1')
}

test('a teacher builds a lesson, adds a PDF, reviews AI drafts and publishes them', async ({ page }) => {
  const course = `Everyday English ${stamp}`
  await login(page, 'prof.anglais')
  await expect(page).toHaveURL(/\/teach$/)

  // Course and lesson.
  await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('link', { name: 'Cours' }).click()
  await expect(page).toHaveURL(/\/content\/courses$/)
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Nouveau cours' }).click()
  const courseDialog = page.getByRole('dialog', { name: 'Nouveau cours' })
  await courseDialog.getByLabel('Titre du cours').fill(course)
  await courseDialog.getByLabel('Langue').selectOption({ label: 'Anglais' })
  await courseDialog.getByLabel('Niveau visé').selectOption('B1')
  await courseDialog.getByRole('button', { name: 'Créer le cours' }).click()
  await expect(page.getByRole('heading', { name: course })).toBeVisible()
  await expectAccessible(page)

  await page.getByRole('button', { name: 'Ajouter une leçon' }).click()
  const lessonDialog = page.getByRole('dialog', { name: 'Ajouter une leçon' })
  await lessonDialog.getByLabel('Titre de la leçon').fill('At the market')
  await lessonDialog.getByLabel('Objectif').fill('Ask for prices and quantities politely.')
  await lessonDialog.getByRole('button', { name: 'Créer la leçon' }).click()
  await expect(page.getByRole('heading', { name: 'At the market' })).toBeVisible()

  // A text block, long enough to be a source for the AI.
  await page.getByRole('button', { name: 'Ajouter un bloc' }).click()
  const blockDialog = page.getByRole('dialog', { name: 'Ajouter un bloc' })
  await blockDialog
    .getByLabel('Texte')
    .fill(
      'At the market we ask how much things cost. How much are the apples? They are two pounds a kilo.\n\nWe use **could** to be polite: could I have half a kilo, please?',
    )
  await blockDialog.getByRole('button', { name: 'Ajouter', exact: true }).click()
  await expect(page.getByText('could I have half a kilo, please?')).toBeVisible()

  // A hand-written multiple-choice question.
  await page.getByRole('button', { name: 'Ajouter un exercice' }).click()
  const exerciseDialog = page.getByRole('dialog', { name: 'Nouvel exercice' })
  await exerciseDialog.getByLabel('Question', { exact: true }).fill('Which request is polite?')
  await exerciseDialog.getByRole('textbox', { name: 'Proposition 1' }).fill('Give me apples.')
  await exerciseDialog.getByRole('textbox', { name: 'Proposition 2' }).fill('Could I have some apples, please?')
  await exerciseDialog.getByRole('textbox', { name: 'Proposition 3' }).fill('Apples. Now.')
  await exerciseDialog.getByLabel('La proposition 2 est la bonne réponse').check()
  await expectAccessible(page)
  await exerciseDialog.getByRole('button', { name: "Créer l'exercice" }).click()
  await expect(page.getByText('Which request is polite?')).toBeVisible()
  await expectAccessible(page)
  const lessonUrl = page.url()

  // A PDF: uploaded, then read by the worker in an isolated process.
  await page.goto('/content/documents')
  await page
    .locator('input[type="file"]')
    .setInputFiles({ name: `market-${stamp}.pdf`, mimeType: 'application/pdf', buffer: makePdf('Shopping at the market: prices, quantities and polite requests.') })
  const row = page.getByRole('row', { name: new RegExp(`market-${stamp}`) })
  await expect(row.getByText('Texte lu')).toBeVisible({ timeout: 30_000 })
  await expectAccessible(page)

  // AI drafts from the lesson text (mock provider in this environment), reviewed then published.
  await page.goto(lessonUrl)
  await page.getByLabel('À partir de').selectOption('lesson_text')
  await page.getByRole('button', { name: 'Lancer la proposition' }).click()
  await expect(page.getByRole('list', { name: 'Propositions précédentes' }).getByText('Terminée')).toBeVisible({ timeout: 30_000 })
  await expect(page.getByText("Proposé par l'IA").first()).toBeVisible()
  await expectAccessible(page)
  await page.getByRole('button', { name: /Publier (le brouillon|les \d+ brouillons)/ }).click()
  await expect(page.getByText(/exercices? publiés?\./)).toBeVisible()
  await expect(page.getByRole('button', { name: /Publier (le brouillon|les \d+ brouillons)/ })).toHaveCount(0)
})
