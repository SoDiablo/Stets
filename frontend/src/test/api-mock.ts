/**
 * API mock for component tests (owner: Kusai). Replaces `fetch` for one test; restored
 * automatically after each test (see setup.ts).
 *
 *   const api = mockApi({
 *     'GET /api/v1/auth/me': { user_id: 1, full_name: 'Ayşe Yılmaz', ... },
 *     'POST /api/v1/auth/login': apiError(401, 'INVALID_CREDENTIALS', 'E-posta adresi veya parola hatalı.'),
 *     'GET /api/v1/equipment/:id': ({ params }) => ({ equipment_id: Number(params.id) }),
 *   })
 *   ...
 *   expect(api.calls[0]).toMatchObject({ method: 'POST', path: '/api/v1/auth/login' })
 *
 * - A plain value answers 200 with that JSON body; `jsonResponse(body, status)` sets the status;
 *   `apiError(...)` builds the backend's uniform error envelope (api-contracts §2).
 * - Paths ignore the query string (it is available as `query`); `:name` matches one segment.
 * - A request without a matching route fails the fetch with an error naming the request, and is
 *   listed in `api.unhandled`. Exceptions: the bell's list (GET /notifications) is empty by default,
 *   and no record can be deleted (GET /records/…/deletable).
 */
import { vi } from 'vitest'

export interface ApiCall {
  method: string
  path: string
  query: URLSearchParams
  params: Record<string, string>
  body: unknown
}

/** JSON body (object/array/primitive) or a ready Response. */
type Answer = Response | object | string | number | boolean | null
export type RouteHandler = (call: ApiCall) => Answer | Promise<Answer>

export interface MockedApi {
  calls: ApiCall[]
  unhandled: string[]
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

export function apiError(
  status: number,
  code: string,
  message: string,
  extra: { rule?: string; details?: Record<string, unknown> } = {},
): Response {
  return jsonResponse(
    {
      error: {
        code,
        ...(extra.rule ? { rule: extra.rule } : {}),
        message,
        ...(extra.details ? { details: extra.details } : {}),
      },
    },
    status,
  )
}

interface CompiledRoute {
  method: string
  pattern: RegExp
  names: string[]
  answer: Answer | RouteHandler
}

function compile(key: string, answer: Answer | RouteHandler): CompiledRoute {
  const [method, path] = key.trim().split(/\s+/, 2)
  if (!method || !path) {
    throw new Error(`Route must look like "GET /api/v1/...", got "${key}"`)
  }
  const names: string[] = []
  const source = path
    .split('/')
    .map((segment) => {
      if (segment.startsWith(':')) {
        names.push(segment.slice(1))
        return '([^/]+)'
      }
      return segment.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    })
    .join('/')
  return { method: method.toUpperCase(), pattern: new RegExp(`^${source}$`), names, answer }
}

async function readBody(init?: RequestInit): Promise<unknown> {
  const body = init?.body
  if (body === undefined || body === null) return undefined
  if (typeof body === 'string') {
    try {
      return JSON.parse(body)
    } catch {
      return body
    }
  }
  return body
}

export function mockApi(routes: Record<string, Answer | RouteHandler>): MockedApi {
  const compiled = Object.entries(routes).map(([key, answer]) => compile(key, answer))
  const api: MockedApi = { calls: [], unhandled: [] }

  const fakeFetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const rawUrl = input instanceof Request ? input.url : String(input)
    const url = new URL(rawUrl, 'http://localhost')
    const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()

    for (const route of compiled) {
      const match = route.method === method ? route.pattern.exec(url.pathname) : null
      if (!match) continue
      const params = Object.fromEntries(
        route.names.map((name, i) => [name, decodeURIComponent(match[i + 1])]),
      )
      const call: ApiCall = {
        method,
        path: url.pathname,
        query: url.searchParams,
        params,
        body: await readBody(init),
      }
      api.calls.push(call)
      const answer =
        typeof route.answer === 'function'
          ? await (route.answer as RouteHandler)(call)
          : route.answer
      // A Response can be read only once: hand out a copy for repeated calls.
      return answer instanceof Response ? answer.clone() : jsonResponse(answer)
    }

    const description = `${method} ${url.pathname}`
    // The bell is on every page: an empty list unless the test defines its own.
    if (description === 'GET /api/v1/notifications') {
      return jsonResponse({ items: [], unread_count: 0 })
    }
    if (/^GET \/api\/v1\/records\/[^/]+\/deletable$/.test(description)) return jsonResponse([])
    api.unhandled.push(description)
    throw new Error(`Beklenmeyen API çağrısı (mockApi içinde tanımlı değil): ${description}`)
  }

  vi.stubGlobal('fetch', vi.fn(fakeFetch))
  return api
}
