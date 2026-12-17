// Regenerates openapi.json from the FastAPI app, then the TypeScript types.
import { execFileSync } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const apiDir = resolve(here, '../../apps/api')
const spec = execFileSync('uv', ['run', 'python', '-m', 'app.export_openapi'], {
  cwd: apiDir,
  encoding: 'utf8',
  maxBuffer: 32 * 1024 * 1024,
})
writeFileSync(resolve(here, 'openapi.json'), spec)
execFileSync('npx', ['openapi-typescript', 'openapi.json', '-o', 'src/schema.ts'], {
  cwd: here,
  stdio: 'inherit',
  shell: process.platform === 'win32',
})
