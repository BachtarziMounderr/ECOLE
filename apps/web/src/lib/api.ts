/** Minimal fetch wrapper; replaced by the generated client (packages/api-client) in Phase 3. */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

export async function apiGet<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, { credentials: 'same-origin', ...init })
  if (!res.ok) throw new ApiError(res.status, `GET ${path} failed`)
  return (await res.json()) as T
}
