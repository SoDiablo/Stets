import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'

const ME = {
  user_id: 1,
  full_name: 'Ayşe Yılmaz',
  email: 'yonetici@stets.local',
  role: { role_id: 1, role_name: 'YONETICI' },
}

const ROLES = [
  { role_id: 1, role_name: 'YONETICI', description: 'Sistem yöneticisi' },
  { role_id: 2, role_name: 'DEPO_SORUMLUSU', description: 'Depo' },
  { role_id: 3, role_name: 'TEKNIK_PERSONEL', description: 'Teknik' },
]

function user(id: number, fullName: string, roleId: number, isActive = true) {
  const role = ROLES[roleId - 1]
  return {
    user_id: id,
    full_name: fullName,
    email: `kullanici${id}@stets.local`,
    phone: '0532 111 22 33',
    role: { role_id: role.role_id, role_name: role.role_name },
    is_active: isActive,
    locked_until: null,
    created_at: '2026-12-08T09:00:00Z',
  }
}

const USERS = [
  { ...user(1, 'Ayşe Yılmaz', 1), email: 'yonetici@stets.local' },
  user(2, 'Ahmet Demir', 2),
  user(3, 'Zeynep Arslan', 3, false),
]

function page(items: unknown[]) {
  return { items, total: items.length, page: 1, page_size: 20 }
}

function openUsers(routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': ME,
    'GET /api/v1/roles': ROLES,
    'GET /api/v1/users': page(USERS),
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/kullanicilar')
  render(<App />)
  return api
}

const listCalls = (calls: ApiCall[]) =>
  calls.filter((call) => call.method === 'GET' && call.path === '/api/v1/users')

async function table() {
  return screen.findByRole('table', { name: 'Kullanıcı listesi' })
}

/** The table row of a user (the header also shows the logged-in user's name). */
function row(name: string) {
  const list = screen.getByRole('table', { name: 'Kullanıcı listesi' })
  return within(list).getByText(name).closest('tr') as HTMLElement
}

describe('Kullanıcı Yönetimi list (FR-04, 9.8)', () => {
  it('shows name, e-mail, role, status and an edit action — no delete', async () => {
    openUsers()
    const list = await table()

    expect(
      within(list)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Ad Soyad', 'E-posta', 'Rol', 'Durum', 'İşlemler'])
    const ahmet = row('Ahmet Demir')
    expect(within(ahmet).getByText('Depo Sorumlusu')).toBeInTheDocument()
    expect(within(ahmet).getByText('Aktif')).toBeInTheDocument()
    expect(within(ahmet).getByRole('switch', { name: 'Ahmet Demir: hesap durumu' })).toBeChecked()
    expect(within(row('Zeynep Arslan')).getByText('Pasif')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ahmet Demir: düzenle' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /sil/i })).not.toBeInTheDocument()
  })

  it('every navigation landmark has its own name (sidebar vs. page numbers)', async () => {
    openUsers()
    await table()

    const names = screen.getAllByRole('navigation').map((nav) => nav.getAttribute('aria-label'))
    expect(names).toContain('Sayfalar')
    expect(names).toContain('Sayfa numaraları')
    expect(new Set(names).size).toBe(names.length)
  })

  it('marks the own account and does not let it be made passive (D-29)', async () => {
    openUsers()
    await table()

    const mine = row('Ayşe Yılmaz')
    expect(within(mine).getByText('Sizin hesabınız')).toBeInTheDocument()
    expect(within(mine).getByRole('switch')).toBeDisabled()
  })

  it('searches after typing stops, filters by role and shows passive accounts on request', async () => {
    const api = openUsers()
    await table()

    expect(listCalls(api.calls)[0].query.get('is_active')).toBe('true')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Kullanıcı ara' }), 'ışık')
    await waitFor(() => expect(listCalls(api.calls).at(-1)?.query.get('q')).toBe('ışık'))
    const typed = listCalls(api.calls).length

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Rol' }), 'TEKNIK_PERSONEL')
    await userEvent.click(screen.getByLabelText('Pasifleri göster'))

    await waitFor(() => expect(listCalls(api.calls).at(-1)?.query.has('is_active')).toBe(false))
    const last = listCalls(api.calls).at(-1)!.query
    expect(last.get('role')).toBe('TEKNIK_PERSONEL')
    expect(last.get('q')).toBe('ışık')
    expect(last.get('page')).toBe('1')
    expect(listCalls(api.calls).length).toBe(typed + 2)
  })

  it('no match: "Sonuç bulunamadı" and clearing the filters shows everyone again', async () => {
    const api = openUsers({
      'GET /api/v1/users': ({ query }: ApiCall) => page(query.get('q') ? [] : USERS),
    })
    await table()

    await userEvent.type(screen.getByRole('searchbox', { name: 'Kullanıcı ara' }), 'yok')
    expect(await screen.findByText('Sonuç bulunamadı')).toBeInTheDocument()
    expect(screen.getByText(/"yok" için eşleşen kullanıcı yok/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Filtreleri Temizle' }))

    expect(await table()).toBeInTheDocument()
    expect(screen.getByRole('searchbox', { name: 'Kullanıcı ara' })).toHaveValue('')
    expect(listCalls(api.calls).at(-1)?.query.get('q')).toBeNull()
  })

  it('a failed list shows the error state with "Tekrar Dene"', async () => {
    let fail = true
    openUsers({
      'GET /api/v1/users': () =>
        fail ? apiError(500, 'INTERNAL_ERROR', 'Beklenmeyen bir hata oluştu.') : page(USERS),
    })

    expect(await screen.findByText('Liste yüklenemedi')).toBeInTheDocument()
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Tekrar Dene' }))

    expect(await table()).toBeInTheDocument()
  })
})

describe('Yeni Kullanıcı (FR-04)', () => {
  it('checks the fields before calling the server', async () => {
    const api = openUsers()
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Yeni Kullanıcı' }))
    const dialog = await screen.findByRole('dialog', { name: 'Yeni Kullanıcı' })
    await userEvent.type(within(dialog).getByLabelText('İlk parola'), 'kisa')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kullanıcıyı Oluştur' }))

    expect(await within(dialog).findByText('Ad soyad zorunludur.')).toBeInTheDocument()
    expect(within(dialog).getByText('E-posta adresi zorunludur.')).toBeInTheDocument()
    expect(within(dialog).getByText('Rol seçin.')).toBeInTheDocument()
    expect(within(dialog).getByText('Parola en az 8 karakter olmalıdır.')).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Ad Soyad')).toHaveFocus()
    expect(api.calls.filter((call) => call.method === 'POST')).toEqual([])
  })

  it('creates the user, closes the form, reports it and reloads the list', async () => {
    const api = openUsers({
      'POST /api/v1/users': ({ body }: ApiCall) => ({
        ...user(9, (body as { full_name: string }).full_name, 2),
        email: (body as { email: string }).email,
      }),
    })
    await table()
    const loads = listCalls(api.calls).length

    await userEvent.click(screen.getByRole('button', { name: 'Yeni Kullanıcı' }))
    const dialog = await screen.findByRole('dialog', { name: 'Yeni Kullanıcı' })
    await userEvent.type(within(dialog).getByLabelText('Ad Soyad'), '  Elif   Şahin ')
    await userEvent.type(within(dialog).getByLabelText('E-posta adresi'), 'Elif.Sahin@STETS.local')
    await userEvent.selectOptions(within(dialog).getByLabelText('Rol'), '2')
    await userEvent.type(within(dialog).getByLabelText('Telefon'), '0533 444 55 66')
    await userEvent.type(within(dialog).getByLabelText('İlk parola'), 'Baslangic-2026')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kullanıcıyı Oluştur' }))

    expect(await screen.findByText('Kullanıcı oluşturuldu: Elif Şahin.')).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      full_name: 'Elif Şahin',
      email: 'elif.sahin@stets.local',
      phone: '0533 444 55 66',
      role_id: 2,
      password: 'Baslangic-2026',
    })
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Yeni Kullanıcı' })).not.toBeInTheDocument(),
    )
    await waitFor(() => expect(listCalls(api.calls).length).toBeGreaterThan(loads))
  })

  it('a used e-mail is shown at the e-mail field and keeps the form filled', async () => {
    openUsers({
      'POST /api/v1/users': apiError(
        409,
        'CONFLICT',
        'Bu e-posta adresi başka bir kullanıcıda kayıtlı.',
        {
          details: { fields: { email: 'Bu e-posta adresi başka bir kullanıcıda kayıtlı.' } },
        },
      ),
    })
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Yeni Kullanıcı' }))
    const dialog = await screen.findByRole('dialog', { name: 'Yeni Kullanıcı' })
    await userEvent.type(within(dialog).getByLabelText('Ad Soyad'), 'Ahmet Demir')
    await userEvent.type(within(dialog).getByLabelText('E-posta adresi'), 'kullanici2@stets.local')
    await userEvent.selectOptions(within(dialog).getByLabelText('Rol'), '2')
    await userEvent.type(within(dialog).getByLabelText('Telefon'), '0533 444 55 66')
    await userEvent.type(within(dialog).getByLabelText('İlk parola'), 'Baslangic-2026')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kullanıcıyı Oluştur' }))

    const email = within(dialog).getByLabelText('E-posta adresi')
    expect(
      await within(dialog).findByText('Bu e-posta adresi başka bir kullanıcıda kayıtlı.'),
    ).toBeInTheDocument()
    expect(email).toHaveAttribute('aria-invalid', 'true')
    expect(email).toHaveFocus()
    expect(within(dialog).getByLabelText('Ad Soyad')).toHaveValue('Ahmet Demir')
  })
})

describe('Kullanıcıyı Düzenle (FR-04, D-29)', () => {
  it('changes the role of another user', async () => {
    const api = openUsers({
      'PATCH /api/v1/users/:id': ({ body }: ApiCall) => ({
        ...user(2, 'Ahmet Demir', 3),
        ...(body as object),
      }),
    })
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Ahmet Demir: düzenle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kullanıcıyı Düzenle' })
    expect(within(dialog).getByLabelText('Ad Soyad')).toHaveValue('Ahmet Demir')
    expect(within(dialog).queryByLabelText('İlk parola')).not.toBeInTheDocument()
    await userEvent.selectOptions(within(dialog).getByLabelText('Rol'), '3')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    expect(await screen.findByText('Değişiklikler kaydedildi: Ahmet Demir.')).toBeInTheDocument()
    const patch = api.calls.find((call) => call.method === 'PATCH')!
    expect(patch.path).toBe('/api/v1/users/2')
    expect(patch.body).toEqual({
      full_name: 'Ahmet Demir',
      email: 'kullanici2@stets.local',
      phone: '0532 111 22 33',
      role_id: 3,
    })
  })

  it('own account: the role is locked and never sent', async () => {
    const api = openUsers({
      'PATCH /api/v1/users/:id': ({ body }: ApiCall) => ({ ...USERS[0], ...(body as object) }),
    })
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Ayşe Yılmaz: düzenle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kullanıcıyı Düzenle' })
    expect(within(dialog).getByLabelText('Rol')).toBeDisabled()
    expect(within(dialog).getByText('Kendi rolünüzü değiştiremezsiniz.')).toBeInTheDocument()
    const name = within(dialog).getByLabelText('Ad Soyad')
    await userEvent.clear(name)
    await userEvent.type(name, 'Ayşe Kaya')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    await screen.findByText('Değişiklikler kaydedildi: Ayşe Kaya.')
    expect(api.calls.find((call) => call.method === 'PATCH')?.body).toEqual({
      full_name: 'Ayşe Kaya',
      email: 'yonetici@stets.local',
      phone: '0532 111 22 33',
    })
  })

  it('a business-rule answer appears at the top of the form with its rule id', async () => {
    openUsers({
      'PATCH /api/v1/users/:id': apiError(
        409,
        'BUSINESS_RULE',
        'Kendi rolünüzü değiştiremezsiniz.',
        {
          rule: 'BR-17',
        },
      ),
    })
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Ahmet Demir: düzenle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kullanıcıyı Düzenle' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    const alert = await within(dialog).findByRole('alert')
    expect(alert).toHaveTextContent('Değişiklik kaydedilemedi.')
    expect(alert).toHaveTextContent('Kendi rolünüzü değiştiremezsiniz.')
    expect(alert).toHaveTextContent('BR-17')
  })
})

describe('Aktif / pasif (BR-16, D-14)', () => {
  it('making a user passive asks first; "Vazgeç" changes nothing', async () => {
    const api = openUsers()
    await table()

    await userEvent.click(screen.getByRole('switch', { name: 'Ahmet Demir: hesap durumu' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kullanıcı pasife alınsın mı?' })
    expect(dialog).toHaveTextContent('Ahmet Demir sisteme giriş yapamaz')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Vazgeç' }))

    expect(api.calls.filter((call) => call.method === 'PATCH')).toEqual([])
  })

  it('"Pasife Al" sends is_active false and reports it', async () => {
    const api = openUsers({
      'PATCH /api/v1/users/:id/status': ({ body }: ApiCall) => ({
        ...user(2, 'Ahmet Demir', 2),
        ...(body as object),
      }),
    })
    await table()

    await userEvent.click(screen.getByRole('switch', { name: 'Ahmet Demir: hesap durumu' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kullanıcı pasife alınsın mı?' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Pasife Al' }))

    expect(
      await screen.findByText('Ahmet Demir pasife alındı; artık giriş yapamaz.'),
    ).toBeInTheDocument()
    const patch = api.calls.find((call) => call.method === 'PATCH')!
    expect(patch.path).toBe('/api/v1/users/2/status')
    expect(patch.body).toEqual({ is_active: false })
  })

  it('activating needs no confirmation', async () => {
    const api = openUsers({
      'PATCH /api/v1/users/:id/status': ({ body }: ApiCall) => ({
        ...user(3, 'Zeynep Arslan', 3),
        ...(body as object),
      }),
    })
    await table()

    await userEvent.click(screen.getByRole('switch', { name: 'Zeynep Arslan: hesap durumu' }))

    expect(
      await screen.findByText('Zeynep Arslan aktifleştirildi; tekrar giriş yapabilir.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'PATCH')?.body).toEqual({ is_active: true })
  })
})
