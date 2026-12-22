import { defineConfig, devices } from '@playwright/test'

// E2E runs against the full stack (`docker compose --profile app up -d --build`) on :8088.
export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/global-setup.ts',
  expect: { timeout: 10_000 },
  fullyParallel: true,
  // The whole stack (single API process, Argon2 logins, axe scans) runs on the dev machine:
  // more than 4 browsers at once saturates it and slows answers past the 10 s expectations.
  workers: 4,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:8088',
    trace: 'retain-on-failure',
    // Entrance animations fade cards in: axe would measure contrast mid-fade. The app honours
    // prefers-reduced-motion (index.css), so the checks see the final rendering.
    reducedMotion: 'reduce',
  },
  projects: [
    { name: 'desktop-chromium', use: { ...devices['Desktop Chrome'] } },
    // Staff spaces are desktop-first: their E2E run on desktop only.
    { name: 'mobile-chromium', use: { ...devices['Pixel 7'] }, testIgnore: /(platform|school|content)\.spec\.ts/ },
  ],
})
