import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, jsonResponse, mockApi, type RouteHandler } from '../../test/api-mock'

const account = (id: number, name: string) => ({
  user_id: id,
  full_name: name,
  email: `k${id}@test.local`,
  phone: null,
  role: { role_id: 2, role_name: 'DEPO_SORUMLUSU' },
  is_active: true,
  locked_until: null,
  created_at: '2027-01-02T09:00:00Z',
  anonymized_at: null,
})
const USERS = [account(5, 'Yanlış Açılan'), account(6, 'Mehmet Demir')]
const ROUTES = {
  'GET /api/v1/auth/me': {
    user_id: 1,
    full_name: 'Ayşe Yılmaz',
    email: 'ayse@test.local',
    role: { role_id: 1, role_name: 'YONETICI' },
  },
  'GET /api/v1/roles': [],
  'GET /api/v1/users': { items: USERS, total: 2, page: 1, page_size: 20 },
  'GET /api/v1/records/users/deletable': [5],
}

async function openDialog(routes: Record<string, unknown>) {
  const api = mockApi({ ...ROUTES, ...routes } as unknown as Record<string, RouteHandler>)
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/kullanicilar')
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Yanlış Açılan: sil' }))
  return { api, dialog: within(await screen.findByRole('dialog')) }
}

describe('Sil (#178)', () => {
  it('is offered only for unused records and needs the typed name', async () => {
    const { api, dialog } = await openDialog({
      'DELETE /api/v1/records/users/:id': jsonResponse(null, 204),
    })
    expect(screen.queryByRole('button', { name: 'Mehmet Demir: sil' })).toBeNull()
    const asked = api.calls.find((call) => call.path.endsWith('/deletable'))
    expect(asked?.query.getAll('ids')).toEqual(['5', '6'])

    const input = dialog.getByLabelText('Onaylamak için kaydın adını yazın')
    await userEvent.type(input, 'Yanlış')
    expect(dialog.getByRole('button', { name: 'Sil' })).toBeDisabled()
    await userEvent.type(input, ' Açılan')
    await userEvent.click(dialog.getByRole('button', { name: 'Sil' }))

    expect(await screen.findByText('Yanlış Açılan silindi.')).toBeInTheDocument()
    expect(api.calls.filter((call) => call.method === 'DELETE').map((call) => call.path)).toEqual([
      '/api/v1/records/users/5',
    ])
  })

  it('offers Pasif when the record was used in the meantime', async () => {
    const message = 'Bu kayıt kullanıldığı için silinemez. Pasif yapabilirsiniz.'
    const { dialog } = await openDialog({
      'DELETE /api/v1/records/users/:id': apiError(409, 'CONFLICT', message),
    })
    await userEvent.type(
      dialog.getByLabelText('Onaylamak için kaydın adını yazın'),
      'Yanlış Açılan',
    )
    await userEvent.click(dialog.getByRole('button', { name: 'Sil' }))

    expect(await dialog.findByText(message)).toBeInTheDocument()
    await userEvent.click(dialog.getByRole('button', { name: 'Pasife Al' }))
    await waitFor(() =>
      expect(screen.getByRole('dialog', { name: 'Kullanıcı pasife alınsın mı?' })).toBeVisible(),
    )
  })
})
