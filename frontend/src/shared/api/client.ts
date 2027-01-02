/**
 * The one HTTP client for the backend (`/api/v1`, api-contracts.md). Owner: Kusai.
 *
 *   const page = await api.get<Page<Equipment>>('/equipment', { q: 'top', page: 1 })
 *   const created = await api.post<Assignment>('/assignments', body)
 *
 * - The session cookie is sent automatically (same origin; Vite proxies /api in development).
 * - Errors arrive as `ApiError` with the contract `code`, Turkish `message`, `rule`, `details`.
 * - A 401 UNAUTHENTICATED anywhere ends the session: the app returns to the login page with
 *   "Oturumunuz sona erdi" (system-architecture §4.4).
 * - `delete` is only for records that were never used (#178, /records); everything else is made
 *   passive (BR-15, BR-16, P-04).
 */

export const API_BASE = '/api/v1'

export interface ApiErrorBody {
  code: string
  message: string
  rule?: string
  details?: Record<string, unknown>
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly rule?: string
  readonly details?: Record<string, unknown>

  constructor(status: number, body: ApiErrorBody) {
    super(body.message)
    this.name = 'ApiError'
    this.status = status
    this.code = body.code
    this.rule = body.rule
    this.details = body.details
  }

  /** Field messages of a 400 VALIDATION_ERROR: `{ email: "Bu alan zorunludur." }`. */
  get fieldErrors(): Record<string, string> {
    const fields = this.details?.fields
    return fields && typeof fields === 'object' ? (fields as Record<string, string>) : {}
  }
}

export const NETWORK_ERROR_MESSAGE =
  'Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.'
const UNEXPECTED_MESSAGE = 'Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.'

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

type Query = Record<string, string | number | boolean | null | undefined>

interface RequestOptions {
  signal?: AbortSignal
  /** Do not treat a 401 as an expired session (login, initial session check). */
  allowUnauthenticated?: boolean
}

let sessionExpiredHandler: (() => void) | null = null

/** Registered once by the auth provider. */
export function onSessionExpired(handler: (() => void) | null): void {
  sessionExpiredHandler = handler
}

function buildUrl(path: string, query?: Query): string {
  const url = `${API_BASE}${path}`
  if (!query) return url
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== '') params.set(key, String(value))
  }
  const search = params.toString()
  return search ? `${url}?${search}` : url
}

function isErrorEnvelope(value: unknown): value is { error: ApiErrorBody } {
  if (!value || typeof value !== 'object' || !('error' in value)) return false
  const error = (value as { error: unknown }).error
  return Boolean(error && typeof error === 'object' && 'code' in error && 'message' in error)
}

async function send(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, { credentials: 'same-origin', ...init })
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === 'AbortError') throw cause
    throw new ApiError(0, { code: 'NETWORK_ERROR', message: NETWORK_ERROR_MESSAGE })
  }
}

/** The ApiError of a failed response; a 401 UNAUTHENTICATED also ends the session. */
function failure(response: Response, payload: unknown, options: RequestOptions): ApiError {
  const error = new ApiError(
    response.status,
    isErrorEnvelope(payload) ? payload.error : { code: 'HTTP_ERROR', message: UNEXPECTED_MESSAGE },
  )
  if (
    response.status === 401 &&
    error.code === 'UNAUTHENTICATED' &&
    !options.allowUnauthenticated
  ) {
    sessionExpiredHandler?.()
  }
  return error
}

async function request<T>(
  method: 'GET' | 'POST' | 'PATCH' | 'DELETE',
  path: string,
  { body, query, ...options }: RequestOptions & { body?: unknown; query?: Query } = {},
): Promise<T> {
  const response = await send(buildUrl(path, query), {
    method,
    headers:
      body === undefined
        ? { Accept: 'application/json' }
        : {
            Accept: 'application/json',
            'Content-Type': body instanceof Blob ? body.type : 'application/json',
          },
    // A file is sent as it is (member photo).
    body: body === undefined || body instanceof Blob ? body : JSON.stringify(body),
    signal: options.signal,
  })

  if (response.status === 204) return undefined as T

  const payload: unknown = await response.json().catch(() => null)

  if (!response.ok) throw failure(response, payload, options)
  return payload as T
}

export interface DownloadedFile {
  blob: Blob
  /** From Content-Disposition (`stok-durumu-2026-12-15.pdf`), else `fallbackName`. */
  fileName: string
}

/** GET a file (PDF, Excel). Errors arrive as ApiError, like every other request. */
async function download(
  path: string,
  query: Query | undefined,
  fallbackName: string,
  options: RequestOptions = {},
): Promise<DownloadedFile> {
  const response = await send(buildUrl(path, query), { method: 'GET', signal: options.signal })
  if (!response.ok) {
    throw failure(response, await response.json().catch(() => null), options)
  }
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const fileName = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallbackName
  return { blob: await response.blob(), fileName }
}

export const api = {
  get: <T>(path: string, query?: Query, options?: RequestOptions) =>
    request<T>('GET', path, { query, ...options }),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>('POST', path, { body, ...options }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>('PATCH', path, { body, ...options }),
  delete: (path: string) => request<void>('DELETE', path),
  download: (
    path: string,
    query: Query | undefined,
    fallbackName: string,
    options?: RequestOptions,
  ) => download(path, query, fallbackName, options),
}
