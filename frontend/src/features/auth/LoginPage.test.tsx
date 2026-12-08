import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi } from '../../test/api-mock'
import { REMEMBERED_EMAIL_KEY } from './login-schema'

const USER = {
  user_id: 1,
  full_name: 'Ayşe Yılmaz',
  email: 'yonetici@stets.local',
  role: { role_id: 1, role_name: 'YONETICI' },
  is_active: true,
  locked_until: null,
  created_at: '2026-12-08T09:00:00Z',
}

function openLogin() {
  window.history.replaceState(null, '', '/giris')
  render(<App />)
}

async function submit(email: string, password: string) {
  if (email) await userEvent.type(screen.getByLabelText('E-posta adresi'), email)
  if (password) await userEvent.type(screen.getByLabelText('Parola'), password)
  await userEvent.click(screen.getByRole('button', { name: 'Giriş Yap' }))
}

describe('LoginPage (FR-01, FR-02, BR-16)', () => {
  it('shows Turkish field errors and focuses the first invalid field', async () => {
    const mock = mockApi({})
    openLogin()

    await submit('', '')

    expect(await screen.findByText('E-posta adresi zorunludur.')).toBeInTheDocument()
    expect(screen.getByText('Parola zorunludur.')).toBeInTheDocument()
    expect(screen.getByLabelText('E-posta adresi')).toHaveFocus()
    expect(screen.getByLabelText('E-posta adresi')).toHaveAttribute('aria-invalid', 'true')
    expect(mock.calls).toEqual([])
  })

  it('rejects a malformed e-mail before calling the server', async () => {
    const mock = mockApi({})
    openLogin()

    await submit('ayse@', 'x')

    expect(await screen.findByText('Geçerli bir e-posta adresi girin.')).toBeInTheDocument()
    expect(mock.calls).toEqual([])
  })

  it('logs in and opens the dashboard', async () => {
    const mock = mockApi({ 'POST /api/v1/auth/login': USER })
    openLogin()

    await submit('  yonetici@stets.local ', 'local-demo-2026')

    expect(await screen.findByRole('heading', { name: 'Genel Bakış' })).toBeInTheDocument()
    expect(mock.calls[0].body).toEqual({
      email: 'yonetici@stets.local',
      password: 'local-demo-2026',
    })
  })

  it('wrong e-mail or password: one generic message', async () => {
    mockApi({
      'POST /api/v1/auth/login': apiError(
        401,
        'INVALID_CREDENTIALS',
        'E-posta adresi veya parola hatalı.',
      ),
    })
    openLogin()

    await submit('yonetici@stets.local', 'yanlis')

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Giriş yapılamadı')
    expect(alert).toHaveTextContent('E-posta adresi veya parola hatalı.')
  })

  it('locked account: title, remaining time and rule id (FR-02)', async () => {
    mockApi({
      'POST /api/v1/auth/login': apiError(
        423,
        'ACCOUNT_LOCKED',
        'Hesabınız geçici olarak kilitlendi. 3 hatalı deneme yapıldı. 15 dakika sonra tekrar deneyin.',
        { details: { locked_until: '2026-12-08T09:15:00Z', remaining_minutes: 15 } },
      ),
    })
    openLogin()

    await submit('yonetici@stets.local', 'yanlis')

    const alert = await screen.findByRole('alert')
    expect(alert.querySelector('b')).toHaveTextContent('Hesabınız geçici olarak kilitlendi')
    expect(alert).toHaveTextContent(
      '3 hatalı deneme yapıldı. 15 dakika sonra tekrar deneyin. (FR-02)',
    )
  })

  it('passive account: "Hesabınız pasif durumdadır." (BR-16)', async () => {
    mockApi({
      'POST /api/v1/auth/login': apiError(403, 'ACCOUNT_INACTIVE', 'Hesabınız pasif durumdadır.'),
    })
    openLogin()

    await submit('pasif@stets.local', 'local-demo-2026')

    expect(await screen.findByRole('alert')).toHaveTextContent('Hesabınız pasif durumdadır.')
  })

  it('server field errors appear at the field', async () => {
    mockApi({
      'POST /api/v1/auth/login': apiError(400, 'VALIDATION_ERROR', 'Girilen bilgiler geçersiz.', {
        details: { fields: { password: 'En fazla 256 karakter olabilir.' } },
      }),
    })
    openLogin()

    await submit('yonetici@stets.local', 'x')

    expect(await screen.findByText('En fazla 256 karakter olabilir.')).toBeInTheDocument()
    expect(screen.getByLabelText('Parola')).toHaveFocus()
  })

  it('unreachable server: says so', async () => {
    mockApi({})
    openLogin()
    // mockApi rejects unknown requests like a failed network call.

    await submit('yonetici@stets.local', 'local-demo-2026')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.',
    )
  })

  it('"Beni Hatırla" stores only the e-mail and fills it next time (D-11)', async () => {
    mockApi({ 'POST /api/v1/auth/login': USER })
    openLogin()

    await userEvent.click(screen.getByLabelText('Beni Hatırla'))
    await submit('yonetici@stets.local', 'local-demo-2026')
    await screen.findByRole('heading', { name: 'Genel Bakış' })

    expect(window.localStorage.getItem(REMEMBERED_EMAIL_KEY)).toBe('yonetici@stets.local')
    expect(JSON.stringify({ ...window.localStorage })).not.toContain('local-demo-2026')
  })

  it('pre-fills a remembered e-mail', () => {
    window.localStorage.setItem(REMEMBERED_EMAIL_KEY, 'depo@stets.local')
    mockApi({})
    openLogin()

    expect(screen.getByLabelText('E-posta adresi')).toHaveValue('depo@stets.local')
    expect(screen.getByLabelText('Beni Hatırla')).toBeChecked()
  })

  it('shows and hides the password', async () => {
    mockApi({})
    openLogin()
    const password = screen.getByLabelText('Parola')

    await userEvent.click(screen.getByRole('button', { name: 'Parolayı göster' }))
    expect(password).toHaveAttribute('type', 'text')
    await userEvent.click(screen.getByRole('button', { name: 'Parolayı gizle' }))
    expect(password).toHaveAttribute('type', 'password')
  })
})
