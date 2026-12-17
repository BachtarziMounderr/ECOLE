import { createHmac } from 'node:crypto'
import { expect, type Page } from '@playwright/test'

export const DEMO_PASSWORD = 'Lingua-Demo-2026'
export const demo = (key: string) => `${key}@demo.example.com`

export async function login(page: Page, key: string, password = DEMO_PASSWORD) {
  await page.goto('/login')
  await page.getByLabel('E-mail ou identifiant').fill(demo(key))
  await page.getByLabel('Mot de passe', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Se connecter' }).click()
}

export async function logout(page: Page) {
  await page.getByRole('button', { name: 'Se déconnecter' }).click()
  await expect(page).toHaveURL(/\/login/)
}

function base32Decode(input: string): Buffer {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'
  let bits = ''
  for (const c of input.replace(/=+$/, '').toUpperCase()) {
    bits += alphabet.indexOf(c).toString(2).padStart(5, '0')
  }
  const bytes = bits.match(/.{8}/g) ?? []
  return Buffer.from(bytes.map((b) => parseInt(b, 2)))
}

/** RFC 6238 TOTP (SHA-1, 30 s, 6 digits) — what authenticator apps compute. */
export function totp(secret: string, now = Date.now()): string {
  const counter = Buffer.alloc(8)
  counter.writeBigUInt64BE(BigInt(Math.floor(now / 1000 / 30)))
  const hmac = createHmac('sha1', base32Decode(secret)).update(counter).digest()
  const offset = hmac[hmac.length - 1] & 0xf
  const code = (hmac.readUInt32BE(offset) & 0x7fffffff) % 1_000_000
  return code.toString().padStart(6, '0')
}

const MAILPIT = process.env.E2E_MAILPIT_URL ?? 'http://localhost:8025'

/** Latest e-mail sent to `to` (local Mailpit), as plain text. */
export async function lastMailTo(to: string): Promise<string> {
  for (let i = 0; i < 20; i++) {
    const res = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${to}"`)}`)
    const list = (await res.json()) as { messages: { ID: string }[] }
    if (list.messages.length) {
      const msg = await fetch(`${MAILPIT}/api/v1/message/${list.messages[0].ID}`)
      return ((await msg.json()) as { Text: string }).Text
    }
    await new Promise((r) => setTimeout(r, 500))
  }
  throw new Error(`no e-mail for ${to}`)
}

/** Pre-enrolled demo super-admin (apps/api/app/seeds/demo.py, dev only). */
export const OPS_TOTP_SECRET = 'LINGUADEMOTOTPSECRETQ2W3E4R5T6Y7'

/** Wait for a TOTP step that has not been used yet (the server refuses replays). */
export async function freshTotp(secret: string, usedSteps: Set<number>): Promise<string> {
  let step = Math.floor(Date.now() / 30_000)
  while (usedSteps.has(step)) {
    await new Promise((r) => setTimeout(r, 30_000 - (Date.now() % 30_000) + 200))
    step = Math.floor(Date.now() / 30_000)
  }
  usedSteps.add(step)
  return totp(secret)
}
