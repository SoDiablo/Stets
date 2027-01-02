import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, jsonResponse, mockApi } from '../../test/api-mock'
import { checkPasswordRules, validatePasswordForm } from './password-rules'

type Role = 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL'

function session(role: Role) {
  return {
    user_id: 7,
    full_name: 'Ayşe Yılmaz',
    email: 'ayse@stets.local',
    role: { role_id: 1, role_name: role },
  }
}

function openSettings() {
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/ayarlar')
  return render(<App />)
}

async function fillForm(current: string, next: string, repeat = next) {
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('Mevcut parola'), current)
  await user.type(screen.getByLabelText('Yeni parola'), next)
  await user.type(screen.getByLabelText('Yeni parola (tekrar)'), repeat)
  return user
}

describe('Ayarlar', () => {
  it('shows the profile from /auth/me', async () => {
    const api = mockApi({ 'GET /api/v1/auth/me': session('DEPO_SORUMLUSU') })
    openSettings()

    expect(await screen.findByRole('heading', { name: 'Ayarlar' })).toBeInTheDocument()
    const list = screen.getByLabelText('Profil bilgileri')
    expect(within(list).getByText('Ayşe Yılmaz')).toBeInTheDocument()
    expect(within(list).getByText('ayse@stets.local')).toBeInTheDocument()
    expect(within(list).getByText('Depo Sorumlusu')).toBeInTheDocument()
    expect(within(list).getByText('Aktif')).toBeInTheDocument()
    expect(
      screen.getByText('Oturumunuz 30 dakika hareketsizlikten sonra kapanır.'),
    ).toBeInTheDocument()
    expect(screen.getByText('MATRİS SRS v2.0')).toBeInTheDocument()
    expect(api.unhandled).toEqual([])
  })

  it('shows Sistem Kuralları only to the Yönetici', async () => {
    mockApi({ 'GET /api/v1/auth/me': session('YONETICI') })
    const { unmount } = openSettings()

    const rules = await screen.findByLabelText('Sistem kuralları')
    expect(within(rules).getByText('3 deneme / 15 dakika')).toBeInTheDocument()
    expect(within(rules).getByText('30 gün')).toBeInTheDocument()
    expect(within(rules).getByText('3 gün önce')).toBeInTheDocument()
    expect(within(rules).getByText('Europe/Istanbul')).toBeInTheDocument()
    unmount()

    for (const role of ['DEPO_SORUMLUSU', 'TEKNIK_PERSONEL'] as const) {
      mockApi({ 'GET /api/v1/auth/me': session(role) })
      const view = openSettings()
      expect(await screen.findByLabelText('Profil bilgileri')).toBeInTheDocument()
      expect(screen.queryByRole('heading', { name: 'Sistem Kuralları' })).not.toBeInTheDocument()
      view.unmount()
    }
  })

  it('shows live rule hints and the mismatch error without calling the API', async () => {
    const api = mockApi({ 'GET /api/v1/auth/me': session('TEKNIK_PERSONEL') })
    openSettings()
    const user = await fillForm('Eski-Parola-1', 'kisa', 'baska')

    const hints = screen.getByRole('list', { name: 'Parola kuralları' })
    expect(within(hints).getByText('En az 8 karakter').closest('li')).toHaveAttribute(
      'data-ok',
      'false',
    )
    expect(within(hints).getByText('Harf ve rakam').closest('li')).toHaveAttribute(
      'data-ok',
      'false',
    )
    expect(screen.getByText('Parolalar eşleşmiyor.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Parolayı Değiştir' }))

    expect(await screen.findByText('En az 8 karakter olmalıdır.')).toBeInTheDocument()
    expect(api.calls.filter((call) => call.method === 'POST')).toEqual([])
  })

  it('changes the password, shows the toast and clears the form', async () => {
    const api = mockApi({
      'GET /api/v1/auth/me': session('DEPO_SORUMLUSU'),
      'POST /api/v1/auth/password/change': jsonResponse(null, 204),
    })
    openSettings()
    const user = await fillForm('Eski-Parola-1', 'Yeni-Parola-2')

    const hints = screen.getByRole('list', { name: 'Parola kuralları' })
    expect(within(hints).getByText('En az 8 karakter').closest('li')).toHaveAttribute(
      'data-ok',
      'true',
    )
    await user.click(screen.getByRole('button', { name: 'Parolayı Değiştir' }))

    expect(await screen.findByText('Parolanız değiştirildi.')).toBeInTheDocument()
    const post = api.calls.find((call) => call.method === 'POST')
    expect(post).toMatchObject({
      path: '/api/v1/auth/password/change',
      body: { current_password: 'Eski-Parola-1', new_password: 'Yeni-Parola-2' },
    })
    await waitFor(() => expect(screen.getByLabelText('Mevcut parola')).toHaveValue(''))
  })

  it('shows the backend error in an alert', async () => {
    mockApi({
      'GET /api/v1/auth/me': session('YONETICI'),
      'POST /api/v1/auth/password/change': apiError(
        400,
        'VALIDATION_ERROR',
        'Mevcut parola hatalı.',
        { details: { fields: { current_password: 'Mevcut parola hatalı.' } } },
      ),
    })
    openSettings()
    const user = await fillForm('Yanlis-Parola-1', 'Yeni-Parola-2')
    await user.click(screen.getByRole('button', { name: 'Parolayı Değiştir' }))

    // The KVKK card below may show its own alert.
    const alert = (await screen.findByText('Parola değiştirilemedi')).closest('[role="alert"]')
    expect(alert).toHaveTextContent('Mevcut parola hatalı.')
  })

  it('toggles the password visibility', async () => {
    mockApi({ 'GET /api/v1/auth/me': session('YONETICI') })
    openSettings()
    const current = await screen.findByLabelText('Mevcut parola')
    expect(current).toHaveAttribute('type', 'password')

    await userEvent.click(screen.getByRole('button', { name: 'Parolaları göster' }))

    expect(current).toHaveAttribute('type', 'text')
    expect(screen.getByLabelText('Yeni parola (tekrar)')).toHaveAttribute('type', 'text')
  })
})

describe('password rules', () => {
  it('needs 8 characters, a letter and a digit', () => {
    expect(checkPasswordRules('abcdefg1')).toEqual({ minLength: true, letterAndDigit: true })
    expect(checkPasswordRules('çğüşöıİ1')).toEqual({ minLength: true, letterAndDigit: true })
    expect(checkPasswordRules('12345678')).toEqual({ minLength: true, letterAndDigit: false })
    expect(checkPasswordRules('abc1')).toEqual({ minLength: false, letterAndDigit: true })
  })

  it('reports empty fields, the same password and a mismatch', () => {
    expect(validatePasswordForm({ current: '', next: '', repeat: '' })).toEqual({
      current: 'Mevcut parolanızı girin.',
      next: 'Yeni parolayı girin.',
      repeat: 'Yeni parolayı tekrar girin.',
    })
    expect(
      validatePasswordForm({ current: 'Parola-123', next: 'Parola-123', repeat: 'Parola-123' }),
    ).toEqual({ next: 'Yeni parola eskisiyle aynı olamaz.' })
    expect(
      validatePasswordForm({ current: 'Eski-1234', next: 'Yeni-1234', repeat: 'Yeni-12345' }),
    ).toEqual({ repeat: 'Parolalar eşleşmiyor.' })
  })
})
