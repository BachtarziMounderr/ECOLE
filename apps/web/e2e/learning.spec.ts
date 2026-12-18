import AxeBuilder from '@axe-core/playwright'
import { expect, request, test, type APIRequestContext, type Page } from '@playwright/test'
import { demo, DEMO_PASSWORD, login } from './helpers'

// Phase 8 (Parcours 1): practice with immediate correction, assessment below the threshold →
// reinforcement, assessment passed → next lesson unlocked, AI practice (mock provider).
test.describe.configure({ timeout: 120_000 })

const SHOTS = process.env.E2E_SHOTS_DIR

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

/** The teacher's API session (same calls as their screens), with the CSRF double-submit header. */
async function teacherApi(baseURL: string): Promise<{ api: APIRequestContext; csrf: Record<string, string> }> {
  const api = await request.newContext({ baseURL })
  const resp = await api.post('/api/v1/auth/login', { data: { login: demo('prof.anglais'), password: DEMO_PASSWORD } })
  expect(resp.ok()).toBeTruthy()
  const token = (await api.storageState()).cookies.find((c) => c.name === '__Host-csrf')?.value ?? ''
  return { api, csrf: { 'X-CSRF-Token': token } }
}

const mcq = (question: string, options: string[], correct: number, notion: string) => ({
  usage: 'assessment',
  type: 'mcq',
  skill: 'grammar',
  prompt: { question, options },
  answer_key: { correct_index: correct, explanation: `La bonne réponse est « ${options[correct]} ».` },
  notion_ids: [notion],
})

async function buildCourse(baseURL: string, title: string) {
  const { api, csrf } = await teacherApi(baseURL)
  const post = async (url: string, data?: unknown) => {
    const r = await api.post(`/api/v1${url}`, { data, headers: csrf })
    expect(r.ok(), `${url}: ${await r.text()}`).toBeTruthy()
    return r.json()
  }
  const course = await post('/content/courses', { language_code: 'en', cefr_level: 'B1', title })
  const notion = await post('/content/notions', { language_code: 'en', kind: 'grammar_rule', front: `irregular past ${title}`, back: 'go → went, see → saw' })
  const lessons: string[] = []
  for (const name of ['Irregular verbs', 'Negative sentences']) {
    const lesson = await post(`/content/courses/${course.id}/lessons`, { title: name, objective: 'Use the past simple' })
    await post(`/content/lessons/${lesson.id}/blocks`, {
      kind: 'text',
      body: { text: 'Irregular verbs change in the past simple: go → went, see → saw, eat → ate. Yesterday I went home and saw a film.' },
    })
    lessons.push(lesson.id)
  }
  const exercises = [
    [lessons[0], mcq("Past of 'go'?", ['goed', 'went', 'gone'], 1, notion.id)],
    [lessons[0], mcq("Past of 'see'?", ['saw', 'seed', 'seen'], 0, notion.id)],
    [
      lessons[0],
      {
        usage: 'practice',
        type: 'fill_blank',
        skill: 'grammar',
        prompt: { text: 'Yesterday we ___ pizza.', hint: '(eat)' },
        answer_key: { answers: [['ate']], explanation: 'eat est irrégulier : ate.' },
        notion_ids: [notion.id],
      },
    ],
    [lessons[1], mcq("Past of 'eat'?", ['eated', 'ate', 'eaten'], 1, notion.id)],
  ] as const
  for (const [lessonId, body] of exercises) {
    const created = await post(`/content/lessons/${lessonId}/exercises`, body)
    await post(`/content/exercises/${created.id}/publish`)
  }
  await post(`/content/courses/${course.id}/publish`)
  const classes = (await (await api.get('/api/v1/teach/classes')).json()) as { id: string; name: string }[]
  const b1 = classes.find((c) => c.name === 'Anglais B1 — Terminale')
  await post(`/content/courses/${course.id}/assignments`, { class_id: b1?.id })
  await api.dispose()
}

test('a learner practises, fails the assessment, reinforces, passes and unlocks the next lesson', async ({ page, baseURL }, info) => {
  const title = `Past simple ${info.project.name} ${Date.now().toString(36)}`
  await buildCourse(baseURL ?? 'http://localhost:8088', title)

  await login(page, 'amel')
  await expect(page).toHaveURL(/\/app$/)
  await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('link', { name: 'Apprendre' }).click()
  await page.getByRole('link', { name: `Ouvrir ${title}` }).click()
  await expect(page.getByText('Leçons validées : 0 sur 2')).toBeVisible()
  await expect(page.getByText('Negative sentences')).toBeVisible()
  await expect(page.getByRole('link', { name: /Negative sentences/ })).toHaveCount(0) // locked
  await page.getByRole('link', { name: /Irregular verbs/ }).click()

  // Practice: wrong answer → correction with the expected answer and the explanation.
  await expect(page.getByRole('heading', { name: 'Irregular verbs' })).toBeVisible()
  await expect(page.getByText('Indice : (eat)')).toBeVisible()
  await page.getByRole('textbox', { name: 'Trou 1' }).fill('eated')
  await page.getByRole('button', { name: 'Vérifier' }).click()
  await expect(page.getByText('Réponse incorrecte')).toBeVisible()
  await expect(page.getByText('Réponse attendue : ate')).toBeVisible()
  await expect(page.getByText('eat est irrégulier : ate.')).toBeVisible()
  await expectAccessible(page)
  await shot(page, '1-lesson-practice')

  // Assessment at 50 %: below the 70 % threshold.
  await page.getByRole('link', { name: "Passer l'évaluation" }).click()
  await expect(page.getByText('Question 1 sur 2')).toBeVisible()
  await page.getByRole('radio', { name: 'went' }).check()
  await page.getByRole('radio', { name: 'seed' }).check()
  await expectAccessible(page)
  await page.getByRole('button', { name: "Rendre l'évaluation" }).click()
  await expect(page.getByRole('heading', { name: 'Pas encore validée' })).toBeVisible()
  await expect(page.getByText('50 %', { exact: true })).toBeVisible()
  await expect(page.getByText('Notions à revoir')).toBeVisible()
  await expectAccessible(page)
  await shot(page, '2-assessment-failed')

  // Back to the lesson: reinforcement is offered; then retake and pass.
  await page.getByRole('link', { name: 'Retravailler la leçon' }).click()
  await expect(page.getByRole('heading', { name: 'Renforcement' })).toBeVisible()
  await page.getByRole('link', { name: "Repasser l'évaluation" }).click()
  await page.getByRole('radio', { name: 'went' }).check()
  await page.getByRole('radio', { name: 'saw' }).check()
  await page.getByRole('button', { name: "Rendre l'évaluation" }).click()
  await expect(page.getByRole('heading', { name: 'Leçon validée, bravo' })).toBeVisible()
  await expect(page.getByText('100 %', { exact: true })).toBeVisible()
  await shot(page, '3-assessment-passed')
  await page.getByRole('link', { name: 'Leçon suivante' }).click()
  await expect(page.getByRole('heading', { name: 'Negative sentences' })).toBeVisible()

  // AI practice (mock provider in automated runs): exercises appear, not counted.
  await page.getByRole('button', { name: 'Préparer 5 exercices' }).click()
  await expect(page.getByText(/ne comptent pas pour la validation de la leçon/)).toBeVisible()
  await expect(page.getByRole('heading', { name: /Exercice 1/ }).first()).toBeVisible()
  await expectAccessible(page)
  await shot(page, '4-ai-practice')

  await page.getByRole('link', { name: title }).click()
  await expect(page.getByText('Leçons validées : 1 sur 2')).toBeVisible()
  await shot(page, '5-course-progress')
})
