import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

/**
 * Fresh, known state before every E2E run: demo data reseeded (dev database only — the seed
 * refuses production) and rate-limit counters cleared. Set E2E_SKIP_SEED=1 to opt out.
 */
export default function globalSetup() {
  if (process.env.E2E_SKIP_SEED) return
  const apiDir = fileURLToPath(new URL('../../api', import.meta.url))
  execFileSync('uv', ['run', 'python', '-m', 'app.seeds.demo', '--reset'], { cwd: apiDir, stdio: 'inherit' })
  execFileSync('docker', ['compose', 'exec', '-T', 'redis', 'redis-cli', '-n', '0', 'FLUSHDB'], {
    cwd: apiDir,
    stdio: 'inherit',
  })
}
