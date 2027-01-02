import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { App } from '../../app/App'
import { ErrorPage } from '../../app/pages/ErrorPage'
import { ApiError } from '../../shared/api/client'
import { apiError, jsonResponse, mockApi, type RouteHandler } from '../../test/api-mock'

const NOTICE = {
  version: '1.1',
  controller_name: 'Örnek Spor Tesisi',
  controller_address: 'Kocaeli',
  controller_email: 'kvkk@ornek.local',
}
const session = (role_name: string, extra: object = {}) => ({
  user_id: 9,
  full_name: 'Elif Şahin',
  email: 'elif@test.local',
  role: { role_id: 4, role_name },
  ...extra,
})
const DATA = {
  full_name: 'Elif Şahin',
  email: 'elif@test.local',
  phone: '0532 111 22 33',
  created_at: '2027-01-02T09:00:00Z',
  privacy_notice_version: '1.1',
  privacy_notice_at: '2027-01-02T09:00:00Z',
  open_assignments: 0,
  erasure_request: null,
}
const REQUEST = {
  request_id: 3,
  member_user_id: 9,
  member_name: 'Elif Şahin',
  status: 'BEKLIYOR',
  reason: 'Taşınıyorum',
  created_at: '2027-01-02T09:00:00Z',
  decided_at: null,
  decided_by_name: null,
  decision_reason: null,
  open_assignments: 0,
}

function open(path: string, routes: Record<string, unknown>) {
  const api = mockApi({ 'GET /api/v1/privacy/notice': NOTICE, ...routes } as unknown as Record<
    string,
    RouteHandler
  >)
  if (routes['GET /api/v1/auth/me']) window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return api
}

describe('KVKK (#178)', () => {
  it('the public texts open without a session and name the facility', async () => {
    open('/kvkk', {})
    expect(await screen.findByRole('heading', { name: 'Aydınlatma Metni' })).toBeInTheDocument()
    expect(
      screen.getByText('Örnek metindir; tesis tarafından gözden geçirilmelidir.'),
    ).toBeInTheDocument()
    expect(await screen.findByText('Örnek Spor Tesisi')).toBeInTheDocument()
    expect(screen.getByText(/bulut sunucusunda barındırılır/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('link', { name: 'Gizlilik Politikası' }))
    expect(await screen.findByRole('heading', { name: 'Gizlilik Politikası' })).toBeInTheDocument()
  })

  it('a member confirms the text once before the app opens', async () => {
    const api = open('/verilerim', {
      'GET /api/v1/auth/me': session('UYE', { privacy_notice_required: true }),
      'POST /api/v1/me/privacy-notice': jsonResponse(null, 204),
      'GET /api/v1/me/data': DATA,
    })
    const go = await screen.findByRole('button', { name: 'Devam Et' })
    expect(go).toBeDisabled()
    expect(api.calls.some((call) => call.path === '/api/v1/me/data')).toBe(false)

    await userEvent.click(screen.getByLabelText('Aydınlatma Metni’ni okudum'))
    await waitFor(() => expect(go).toBeEnabled())
    await userEvent.click(go)

    expect(await screen.findByRole('heading', { level: 1, name: 'Verilerim' })).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({ version: '1.1' })
  })

  it('the member asks for the erasure with an optional reason', async () => {
    const api = open('/verilerim', {
      'GET /api/v1/auth/me': session('UYE'),
      'GET /api/v1/me/data': DATA,
      'POST /api/v1/me/erasure-requests': jsonResponse({ ...DATA, erasure_request: REQUEST }, 201),
    })
    await userEvent.click(
      await screen.findByRole('button', { name: 'Verilerimin silinmesini talep et' }),
    )
    await userEvent.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Talebi Gönder' }),
    )

    expect(await screen.findByText('Bekliyor')).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({ reason: null })
    expect(screen.queryByRole('button', { name: /silinmesini talep et/ })).toBeNull()
  })

  it('Yönetici rejects only with a reason', async () => {
    const api = open('/kvkk-talepleri', {
      'GET /api/v1/auth/me': session('YONETICI'),
      'GET /api/v1/privacy/erasure-requests': {
        items: [REQUEST],
        total: 1,
        page: 1,
        page_size: 20,
      },
      'POST /api/v1/privacy/erasure-requests/:id/reject': { ...REQUEST, status: 'REDDEDILDI' },
    })
    await userEvent.click(await screen.findByRole('button', { name: /talebi reddet/ }))
    const dialog = within(screen.getByRole('dialog'))
    const reject = dialog.getByRole('button', { name: 'Talebi Reddet' })
    expect(reject).toBeDisabled()
    await userEvent.type(dialog.getByLabelText('Ret gerekçesi'), 'Açık borç')
    await userEvent.click(reject)

    await screen.findByText('Talep reddedildi; üyeye bildirildi.')
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({ reason: 'Açık borç' })
  })

  it('a decision without a note shows who decided, no empty line', async () => {
    const decided = { ...REQUEST, status: 'ONAYLANDI', decided_by_name: 'Ayşe Yılmaz' }
    open('/kvkk-talepleri', {
      'GET /api/v1/auth/me': session('YONETICI'),
      'GET /api/v1/privacy/erasure-requests': {
        items: [{ ...decided, decided_at: '2027-01-02T10:00:00Z' }],
        total: 1,
        page: 1,
        page_size: 20,
      },
    })
    const row = within(await screen.findByRole('row', { name: /Elif Şahin/ }))
    expect(row.getByText('Ayşe Yılmaz')).toBeInTheDocument()
    expect(row.getByText('02.01.2027 13:00')).toBeInTheDocument()
    expect(row.queryByText('—')).toBeNull()
  })

  it('an open zimmet blocks the approval', async () => {
    open('/kvkk-talepleri', {
      'GET /api/v1/auth/me': session('YONETICI'),
      'GET /api/v1/privacy/erasure-requests': {
        items: [{ ...REQUEST, open_assignments: 1 }],
        total: 1,
        page: 1,
        page_size: 20,
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: /talebi onayla/ }))
    const dialog = within(screen.getByRole('dialog'))
    expect(dialog.getByText('Üyenin açık zimmeti var.')).toBeInTheDocument()
    expect(dialog.getByRole('button', { name: 'Onayla ve Anonimleştir' })).toBeDisabled()
  })
})

describe('unexpected errors (#178)', () => {
  const MESSAGE = 'Beklenmeyen bir hata oluştu. Hata numarası: 4f1c'

  it('a failed request shows the message of the server with its error number', async () => {
    open('/verilerim', {
      'GET /api/v1/auth/me': session('UYE'),
      'GET /api/v1/me/data': apiError(500, 'INTERNAL_ERROR', MESSAGE),
    })
    expect(await screen.findByText(MESSAGE)).toBeInTheDocument()
  })

  it('a broken page shows a message instead of a blank screen', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const Broken = () => {
      throw new ApiError(500, { code: 'INTERNAL_ERROR', message: MESSAGE })
    }
    const router = createMemoryRouter([
      { path: '/', element: <Broken />, errorElement: <ErrorPage /> },
    ])
    render(<RouterProvider router={router} />)
    expect(await screen.findByRole('heading', { name: 'Sayfa açılamadı' })).toBeInTheDocument()
    expect(screen.getByText(MESSAGE)).toBeInTheDocument()
  })
})
