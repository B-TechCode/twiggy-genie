export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000/api'
).replace(/\/+$/, '')

export class ApiError extends Error {
  status: number
  code?: string
  details?: unknown

  constructor(message: string, status: number, code?: string, details?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

function readError(body: unknown, status: number): ApiError {
  const record = body && typeof body === 'object' ? body as Record<string, unknown> : {}
  const detail = record.detail
  const detailRecord = detail && typeof detail === 'object'
    ? detail as Record<string, unknown>
    : {}
  const validationMessage = Array.isArray(detail)
    ? detail.map((entry) => {
      if (!entry || typeof entry !== 'object') return ''
      const issue = entry as Record<string, unknown>
      const location = Array.isArray(issue.loc) ? issue.loc.filter((part) => part !== 'body').join('.') : ''
      return [location, typeof issue.msg === 'string' ? issue.msg : 'Invalid value'].filter(Boolean).join(': ')
    }).filter(Boolean).join('; ')
    : ''
  const message = typeof detail === 'string'
    ? detail
    : typeof detailRecord.message === 'string'
      ? detailRecord.message
      : validationMessage || (typeof record.message === 'string'
        ? record.message
        : `Request failed (${status}).`)
  return new ApiError(
    message,
    status,
    typeof detailRecord.code === 'string' ? detailRecord.code : undefined,
    detailRecord.details ?? detailRecord,
  )
}

export async function apiRequest<T>(
  path: string,
  token?: string | null,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers })
  const body = response.status === 204 ? null : await response.json().catch(() => null) as unknown
  if (!response.ok) throw readError(body, response.status)
  return body as T
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Your session expired. Please sign in again.'
    return error.message
  }
  if (error instanceof Error) return error.message
  return 'Something went wrong. Please try again.'
}
