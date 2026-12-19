import { expect, test } from '@playwright/test'

test('home redirects anonymous visitors to the login page', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Connexion' })).toBeVisible()
})

test('API readiness reports database and redis up', async ({ request }) => {
  const res = await request.get('/api/ready')
  expect(res.status()).toBe(200)
  expect(await res.json()).toMatchObject({ status: 'ready', database: true, redis: true })
})

test('unknown pages show a helpful not-found screen', async ({ page }) => {
  await page.goto('/nope-not-here')
  await expect(page.getByRole('heading', { name: 'Page introuvable' })).toBeVisible()
})

test('every response carries the security headers (REQ-SEC-008)', async ({ request }) => {
  for (const path of ['/', '/api/ready']) {
    const headers = (await request.get(path)).headers()
    expect(headers['content-security-policy']).toContain("default-src 'self'")
    expect(headers['content-security-policy']).toContain("frame-ancestors 'none'")
    expect(headers['x-content-type-options']).toBe('nosniff')
    expect(headers['x-frame-options']).toBe('DENY')
    expect(headers['referrer-policy']).toBe('strict-origin-when-cross-origin')
    expect(headers.server).toBeUndefined()
  }
})
