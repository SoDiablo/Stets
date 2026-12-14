import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi } from '../../test/api-mock'

const SESSION = {
  user_id: 1,
  full_name: 'Ayşe Yılmaz',
  email: 'yonetici@stets.local',
  role: { role_id: 1, role_name: 'YONETICI' },
}

const LOGS = {
  items: [
    {
      audit_id: 1,
      user_id: 1,
      user_name: 'Ayşe Yılmaz',
      user_role: 'YONETICI',
      action: 'LOGIN_SUCCESS',
      entity_type: 'user',
      entity_id: 1,
      details: { email: 'yonetici@stets.local' },
      ip_address: '127.0.0.1',
      created_at: '2026-12-14T10:00:00Z',
    },
  ],
  total: 1,
  page: 1,
  page_size: 20,
}

function openAudit(role: 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL' = 'YONETICI') {
  void role
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/denetim')
  return render(<App />)
}

describe('Denetim Kayıtları', () => {
  it('renders rows and readable details for Yönetici', async () => {
    const api = mockApi({
      'GET /api/v1/auth/me': SESSION,
      'GET /api/v1/audit-logs': LOGS,
    })
    openAudit()

    expect(await screen.findByRole('heading', { name: 'Denetim Kayıtları' })).toBeInTheDocument()
    expect(await screen.findByText('Giriş başarılı')).toBeInTheDocument()
    expect(screen.getByText(/yonetici@stets.local/)).toBeInTheDocument()
    expect(api.unhandled).toEqual([])
  })

  it('sends the changed action filter to the API', async () => {
    const api = mockApi({
      'GET /api/v1/auth/me': SESSION,
      'GET /api/v1/audit-logs': LOGS,
    })
    openAudit()
    await screen.findByRole('heading', { name: 'Denetim Kayıtları' })

    await userEvent.type(screen.getByLabelText('İşlem ara'), 'LOGIN_FAILED')

    await waitFor(() =>
      expect(
        api.calls
          .filter((call) => call.path === '/api/v1/audit-logs')
          .at(-1)
          ?.query.get('action'),
      ).toBe('LOGIN_FAILED'),
    )
  })

  it.each(['DEPO_SORUMLUSU', 'TEKNIK_PERSONEL'] as const)('hides the menu for %s', async (role) => {
    mockApi({
      'GET /api/v1/auth/me': {
        ...SESSION,
        role: { role_id: role === 'DEPO_SORUMLUSU' ? 2 : 3, role_name: role },
      },
      'GET /api/v1/audit-logs': apiError(403, 'FORBIDDEN', 'Yetkiniz yok.'),
    })
    openAudit(role)
    await screen.findByRole('heading', { name: 'Bu sayfaya erişim yetkiniz yok' })
    expect(screen.queryByRole('link', { name: 'Denetim Kayıtları' })).not.toBeInTheDocument()
  })
})
