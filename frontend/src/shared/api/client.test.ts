import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiError, jsonResponse, mockApi } from '../../test/api-mock'
import { api, ApiError, NETWORK_ERROR_MESSAGE, onSessionExpired } from './client'

afterEach(() => onSessionExpired(null))

describe('api client', () => {
  it('sends JSON to /api/v1 and returns the parsed body', async () => {
    const mock = mockApi({
      'POST /api/v1/assignments': ({ body }) => jsonResponse({ id: 7, ...(body as object) }, 201),
    })

    const created = await api.post<{ id: number; quantity: number }>('/assignments', {
      quantity: 2,
    })

    expect(created).toEqual({ id: 7, quantity: 2 })
    expect(mock.calls[0].body).toEqual({ quantity: 2 })
  })

  it('drops empty query values', async () => {
    const mock = mockApi({ 'GET /api/v1/equipment': { items: [] } })

    await api.get('/equipment', { q: 'top', category_id: undefined, status: '', page: 2 })

    expect(Object.fromEntries(mock.calls[0].query)).toEqual({ q: 'top', page: '2' })
  })

  it('turns the error envelope into an ApiError', async () => {
    mockApi({
      'POST /api/v1/assignments': apiError(
        409,
        'BUSINESS_RULE',
        'Zimmet miktarı kullanılabilir stoktan fazla olamaz.',
        {
          rule: 'BR-04',
          details: { available: 3 },
        },
      ),
    })

    const error = await api.post('/assignments', {}).catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 409,
      code: 'BUSINESS_RULE',
      rule: 'BR-04',
      message: 'Zimmet miktarı kullanılabilir stoktan fazla olamaz.',
      details: { available: 3 },
    })
  })

  it('exposes field errors of a 400', async () => {
    mockApi({
      'POST /api/v1/users': apiError(400, 'VALIDATION_ERROR', 'Girilen bilgiler geçersiz.', {
        details: { fields: { email: 'Bu alan zorunludur.' } },
      }),
    })

    const error = (await api.post('/users', {}).catch((e: unknown) => e)) as ApiError

    expect(error.fieldErrors).toEqual({ email: 'Bu alan zorunludur.' })
  })

  it('reports an expired session on 401 UNAUTHENTICATED', async () => {
    const expired = vi.fn()
    onSessionExpired(expired)
    mockApi({ 'GET /api/v1/alerts': apiError(401, 'UNAUTHENTICATED', 'Oturumunuz sona erdi.') })

    await expect(api.get('/alerts')).rejects.toBeInstanceOf(ApiError)
    expect(expired).toHaveBeenCalledOnce()
  })

  it('does not report wrong credentials or opted-out requests as an expired session', async () => {
    const expired = vi.fn()
    onSessionExpired(expired)
    mockApi({
      'POST /api/v1/auth/login': apiError(
        401,
        'INVALID_CREDENTIALS',
        'E-posta adresi veya parola hatalı.',
      ),
      'GET /api/v1/auth/me': apiError(401, 'UNAUTHENTICATED', 'Oturumunuz sona erdi.'),
    })

    await api.post('/auth/login', {}).catch(() => {})
    await api.get('/auth/me', undefined, { allowUnauthenticated: true }).catch(() => {})

    expect(expired).not.toHaveBeenCalled()
  })

  it('reports an unreachable server in Turkish', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    const error = (await api.get('/alerts').catch((e: unknown) => e)) as ApiError

    expect(error).toMatchObject({
      status: 0,
      code: 'NETWORK_ERROR',
      message: NETWORK_ERROR_MESSAGE,
    })
  })

  it('returns nothing for 204 and knows only these methods', async () => {
    mockApi({ 'POST /api/v1/auth/logout': jsonResponse(null, 204) })

    await expect(api.post('/auth/logout')).resolves.toBeUndefined()
    expect(Object.keys(api)).toEqual(['get', 'post', 'patch', 'delete', 'download'])
  })

  it('download returns the file and its name from Content-Disposition (FR-41)', async () => {
    const mock = mockApi({
      'GET /api/v1/reports/stock-status/export': new Response('%PDF-1.4', {
        headers: { 'Content-Disposition': 'attachment; filename="stok-durumu-2026-12-15.pdf"' },
      }),
    })

    const file = await api.download(
      '/reports/stock-status/export',
      { format: 'pdf', q: '' },
      'x.pdf',
    )

    expect(file.fileName).toBe('stok-durumu-2026-12-15.pdf')
    expect(await file.blob.text()).toBe('%PDF-1.4')
    expect(mock.calls[0].method).toBe('GET')
    expect(mock.calls[0].query.toString()).toBe('format=pdf')
  })

  it('a failed download throws the ApiError of the response', async () => {
    mockApi({
      'GET /api/v1/reports/maintenance/export': apiError(403, 'FORBIDDEN', 'Yetkiniz yok.'),
    })

    await expect(api.download('/reports/maintenance/export', {}, 'x.pdf')).rejects.toMatchObject({
      status: 403,
      code: 'FORBIDDEN',
    })
  })
})
