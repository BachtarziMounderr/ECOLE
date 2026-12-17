import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

test('home page loads and reaches the API through the same origin', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Lingua AI' })).toBeVisible()
  await expect(page.getByRole('status')).toHaveText('Service disponible')
})

test('home page has no detectable WCAG A/AA violations', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('status')).toHaveText('Service disponible')
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(results.violations).toEqual([])
})

test('API readiness reports database and redis up', async ({ request }) => {
  const res = await request.get('/api/ready')
  expect(res.status()).toBe(200)
  expect(await res.json()).toMatchObject({ status: 'ready', database: true, redis: true })
})
