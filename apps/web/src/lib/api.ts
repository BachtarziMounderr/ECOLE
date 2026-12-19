/**
 * Typed API client (generated from the FastAPI OpenAPI contract).
 * - same-origin cookies (httpOnly session), CSRF double-submit header on mutations
 * - transparent single retry after refreshing an expired access token
 */
import type { paths } from '@lingua/api-client'
import createClient from 'openapi-fetch'

const CSRF_COOKIE = '__Host-csrf'
const MUTATING = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

export interface Problem {
  type?: string
  title?: string
  status: number
  code: string
  detail?: string
  errors?: { field: string; code: string; message: string }[]
  request_id?: string
}

export class ApiError extends Error {
  constructor(public readonly problem: Problem) {
    super(problem.detail ?? problem.code)
  }
  get status() {
    return this.problem.status
  }
  get code() {
    return this.problem.code
  }
}

function readCookie(name: string): string | undefined {
  return document.cookie
    .split('; ')
    .find((c) => c.startsWith(`${name}=`))
    ?.slice(name.length + 1)
}

let refreshing: Promise<boolean> | null = null

async function refreshSession(): Promise<boolean> {
  refreshing ??= fetch('/api/v1/auth/refresh', { method: 'POST', credentials: 'same-origin' })
    .then((r) => r.ok)
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

function withCsrf(request: Request): Request {
  if (!MUTATING.has(request.method)) return request
  const token = readCookie(CSRF_COOKIE)
  if (!token) return request
  const headers = new Headers(request.headers)
  headers.set('X-CSRF-Token', token)
  return new Request(request, { headers })
}

async function apiFetch(input: Request): Promise<Response> {
  const retryable = input.clone()
  const response = await fetch(withCsrf(input))
  if (response.status !== 401 || input.url.includes('/api/v1/auth/')) return response
  const body = (await response.clone().json().catch(() => null)) as Problem | null
  if (body?.code === 'token_expired' || body?.code === 'token_rotated') {
    if (body.code === 'token_rotated' || (await refreshSession())) {
      return fetch(withCsrf(retryable))
    }
  }
  return response
}

// Absolute same-origin base: identical in the browser, and resolvable where `Request` needs an
// absolute URL (unit tests).
export const api = createClient<paths>({ baseUrl: globalThis.location?.origin ?? '', credentials: 'same-origin', fetch: apiFetch })

/** Unwrap an openapi-fetch result: return data or throw a typed ApiError. */
export async function unwrap<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await promise
  if (error !== undefined || !response.ok) {
    const problem = (error ?? {}) as Partial<Problem>
    throw new ApiError({
      status: response.status,
      code: problem.code ?? 'http_error',
      ...problem,
    } as Problem)
  }
  return data as T
}
