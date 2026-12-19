import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

/**
 * Fresh, known state before every E2E run: demo data reseeded (dev database only — the seed
 * refuses production) and rate-limit counters cleared. Set E2E_SKIP_SEED=1 to opt out.
 */
export default function globalSetup() {
  const apiDir = fileURLToPath(new URL('../../api', import.meta.url))
  // Never real (paid or quota-limited) AI calls in automated tests: the stack must run the mock.
  const provider = execFileSync(
    'docker',
    ['compose', 'exec', '-T', 'api', 'python', '-c', 'from app.integrations.llm.gateway import provider_name; print(provider_name())'],
    { cwd: apiDir, encoding: 'utf8' },
  ).trim()
  if (provider !== 'mock' && !process.env.E2E_ALLOW_REAL_AI) {
    throw new Error(
      `The running API uses the "${provider}" AI provider. Restart it on the mock before the E2E suite:\n` +
        '  LLM_PROVIDER=mock docker compose --profile app up -d api worker\n' +
        'then back to the real provider afterwards: docker compose --profile app up -d api worker',
    )
  }
  if (process.env.E2E_SKIP_SEED) return
  execFileSync('uv', ['run', 'python', '-m', 'app.seeds.demo', '--reset'], { cwd: apiDir, stdio: 'inherit' })
  execFileSync('docker', ['compose', 'exec', '-T', 'redis', 'redis-cli', '-n', '0', 'FLUSHDB'], {
    cwd: apiDir,
    stdio: 'inherit',
  })
}
