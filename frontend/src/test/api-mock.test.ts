import { describe, expect, it } from 'vitest'
import { apiError, jsonResponse, mockApi } from './api-mock'

describe('mockApi', () => {
  it('answers a plain value with 200 JSON and records the call', async () => {
    const api = mockApi({ 'GET /api/v1/auth/me': { user_id: 1, full_name: 'Ayşe Yılmaz' } })

    const response = await fetch('/api/v1/auth/me')

    expect(response.status).toBe(200)
    expect(await response.json()).toEqual({ user_id: 1, full_name: 'Ayşe Yılmaz' })
    expect(api.calls).toHaveLength(1)
    expect(api.calls[0]).toMatchObject({ method: 'GET', path: '/api/v1/auth/me' })
  })

  it('builds the uniform error envelope', async () => {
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

    const response = await fetch('/api/v1/assignments', { method: 'POST', body: '{}' })

    expect(response.status).toBe(409)
    expect(await response.json()).toEqual({
      error: {
        code: 'BUSINESS_RULE',
        rule: 'BR-04',
        message: 'Zimmet miktarı kullanılabilir stoktan fazla olamaz.',
        details: { available: 3 },
      },
    })
  })

  it('passes path parameters, query and JSON body to a handler', async () => {
    const api = mockApi({
      'PATCH /api/v1/equipment/:id/status': ({ params, body }) => ({
        id: Number(params.id),
        ...(body as object),
      }),
    })

    const response = await fetch('/api/v1/equipment/42/status?x=1', {
      method: 'PATCH',
      body: JSON.stringify({ status: 'PASIF' }),
    })

    expect(await response.json()).toEqual({ id: 42, status: 'PASIF' })
    expect(api.calls[0].query.get('x')).toBe('1')
    expect(api.calls[0].body).toEqual({ status: 'PASIF' })
  })

  it('serves the same Response to repeated calls', async () => {
    mockApi({ 'GET /api/v1/alerts': jsonResponse({ items: [] }, 200) })

    await fetch('/api/v1/alerts')
    const second = await fetch('/api/v1/alerts')

    expect(await second.json()).toEqual({ items: [] })
  })

  it('fails loudly on a request without a route', async () => {
    const api = mockApi({ 'GET /api/v1/auth/me': {} })

    await expect(fetch('/api/v1/users', { method: 'POST' })).rejects.toThrow('POST /api/v1/users')
    expect(api.unhandled).toEqual(['POST /api/v1/users'])
  })

  it('does not match another method on the same path', async () => {
    mockApi({ 'GET /api/v1/auth/me': {} })

    await expect(fetch('/api/v1/auth/me', { method: 'DELETE' })).rejects.toThrow(
      'DELETE /api/v1/auth/me',
    )
  })
})

describe('after each test', () => {
  it('restores the real fetch', () => {
    expect(globalThis.fetch).not.toHaveProperty('mock')
  })
})
