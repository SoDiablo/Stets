import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import {
  apiError,
  jsonResponse,
  mockApi,
  type ApiCall,
  type RouteHandler,
} from '../../test/api-mock'

const UYE = { role_id: 4, role_name: 'UYE' }

function member(id: number, fullName: string) {
  return {
    user_id: id,
    full_name: fullName,
    email: `uye${id}@test.local`,
    phone: '0532 111 22 33',
    person_id: id + 100,
    role: UYE,
    is_active: true,
    locked_until: null,
    created_at: '2027-01-02T09:00:00Z',
  }
}

function open(path: string, routes: Record<string, unknown>, session = false) {
  const api = mockApi(routes as Record<string, RouteHandler>)
  if (session) window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return api
}

const NOTICE = {
  version: '1.0',
  controller_name: 'Örnek Tesis',
  controller_address: 'Kocaeli',
  controller_email: 'kvkk@ornek.local',
}

const posts = (calls: ApiCall[]) => calls.filter((call) => call.method === 'POST')

describe('Hesap oluştur (/kayit)', () => {
  async function fill(overrides: Record<string, string> = {}) {
    const values = {
      'Ad Soyad': 'Elif Şahin',
      'E-posta adresi': 'Elif@TEST.com',
      Telefon: '05321112233',
      Parola: 'Uye-Parola-2026',
      'Parola (tekrar)': 'Uye-Parola-2026',
      ...overrides,
    }
    for (const [label, value] of Object.entries(values)) {
      if (value) await userEvent.type(screen.getByLabelText(label), value)
    }
    await userEvent.click(screen.getByRole('checkbox', { name: 'Aydınlatma Metni’ni okudum' }))
    await userEvent.click(screen.getByRole('button', { name: 'Hesap Oluştur' }))
  }

  it('is linked from the login page', async () => {
    open('/giris', {})

    await userEvent.click(await screen.findByRole('link', { name: 'Hesap oluştur' }))

    expect(await screen.findByRole('heading', { name: 'Üye hesabı oluşturun' })).toBeInTheDocument()
  })

  it('registers without a role, logs in and opens the member area', async () => {
    const api = open('/kayit', {
      'GET /api/v1/privacy/notice': NOTICE,
      'POST /api/v1/members/register': jsonResponse(member(9, 'Elif Şahin'), 201),
      'POST /api/v1/auth/login': member(9, 'Elif Şahin'),
    })
    await screen.findByRole('heading', { name: 'Üye hesabı oluşturun' })

    await fill()

    expect(await screen.findByRole('heading', { name: 'Randevularım' })).toBeInTheDocument()
    expect(posts(api.calls).map((call) => call.body)).toEqual([
      {
        full_name: 'Elif Şahin',
        email: 'elif@test.com',
        phone: '05321112233',
        password: 'Uye-Parola-2026',
        privacy_notice_version: '1.0',
      },
      { email: 'elif@test.com', password: 'Uye-Parola-2026' },
    ])
  })

  it.each([
    [{ Telefon: '' }, 'Telefon numarası zorunludur.'],
    [
      { Telefon: '12345' },
      'Geçerli bir telefon numarası girin (ör. 0532 000 00 00 veya +49 151 23456789).',
    ],
    [
      { Telefon: '+90 132 111 22 33' },
      'Geçerli bir telefon numarası girin (ör. 0532 000 00 00 veya +49 151 23456789).',
    ],
    [{ Parola: 'yalnizharf' }, 'Parola en az bir harf ve bir rakam içermelidir.'],
    [{ 'Parola (tekrar)': 'Baska-Parola-1' }, 'Parolalar eşleşmiyor.'],
  ])('checks the form before asking the server: %o', async (overrides, message) => {
    const api = open('/kayit', {})
    await screen.findByRole('heading', { name: 'Üye hesabı oluşturun' })

    await fill(overrides as unknown as Record<string, string>)

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(api.calls).toEqual([])
  })

  it('accepts an international number and shows the registration limit message', async () => {
    const message = 'Bu ağdan çok fazla kayıt denemesi yapıldı. 60 dakika sonra tekrar deneyin.'
    const api = open('/kayit', {
      'GET /api/v1/privacy/notice': NOTICE,
      'POST /api/v1/members/register': apiError(429, 'TOO_MANY_REQUESTS', message),
    })
    await screen.findByRole('heading', { name: 'Üye hesabı oluşturun' })

    await fill({ Telefon: '+49 151 23456789' })

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(posts(api.calls)[0].body).toMatchObject({ phone: '+49 151 23456789' })
  })

  it('needs the Aydınlatma Metni to be marked as read; no other consent is asked', async () => {
    const api = open('/kayit', {})
    await screen.findByRole('heading', { name: 'Üye hesabı oluşturun' })

    expect(screen.getAllByRole('checkbox')).toHaveLength(1)
    expect(screen.getByRole('link', { name: 'Aydınlatma Metni' })).toHaveAttribute('href', '/kvkk')
    await userEvent.click(screen.getByRole('button', { name: 'Hesap Oluştur' }))

    expect(
      await screen.findByText('Devam etmek için metni okuyup işaretleyin.'),
    ).toBeInTheDocument()
    expect(api.calls).toEqual([])
  })

  it('shows a taken e-mail at the field', async () => {
    const message = 'Bu e-posta adresi başka bir kullanıcıda kayıtlı.'
    open('/kayit', {
      'GET /api/v1/privacy/notice': NOTICE,
      'POST /api/v1/members/register': apiError(409, 'CONFLICT', message, {
        details: { fields: { email: message } },
      }),
    })
    await screen.findByRole('heading', { name: 'Üye hesabı oluşturun' })

    await fill()

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(screen.getByLabelText('E-posta adresi')).toHaveFocus()
  })

  it('does not offer to register again when only the login failed', async () => {
    open('/kayit', {
      'GET /api/v1/privacy/notice': NOTICE,
      'POST /api/v1/members/register': jsonResponse(member(9, 'Elif Şahin'), 201),
      'POST /api/v1/auth/login': apiError(500, 'INTERNAL_ERROR', 'Hata'),
    })
    await screen.findByRole('heading', { name: 'Üye hesabı oluşturun' })

    await fill()

    expect(
      await screen.findByRole('heading', { name: 'Hesabınız oluşturuldu' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Hesap Oluştur' })).not.toBeInTheDocument()
  })
})

describe('Üyeler (/uyeler)', () => {
  const TEKNIK = {
    user_id: 3,
    full_name: 'Zeynep Arslan',
    email: 'teknik@stets.local',
    role: { role_id: 3, role_name: 'TEKNIK_PERSONEL' },
  }

  function openMembers(routes: Record<string, unknown> = {}, items = [member(9, 'Elif Şahin')]) {
    return open(
      '/uyeler',
      {
        'GET /api/v1/auth/me': TEKNIK,
        'GET /api/v1/members': { items, total: items.length, page: 1, page_size: 20 },
        'POST /api/v1/members': jsonResponse(member(10, 'Can Kaya'), 201),
        ...routes,
      },
      true,
    )
  }

  async function openForm() {
    await userEvent.click(await screen.findByRole('button', { name: 'Yeni Üye' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Yeni Üye' }))
    await userEvent.type(dialog.getByLabelText('Ad Soyad'), 'Can Kaya')
    await userEvent.type(dialog.getByLabelText('E-posta adresi'), 'can@test.com')
    await userEvent.type(dialog.getByLabelText('Telefon'), '0532 111 22 33')
    await userEvent.type(dialog.getByLabelText('İlk parola'), 'Uye-Parola-2026')
    return dialog
  }

  it('lists the members', async () => {
    openMembers()

    const table = await screen.findByRole('table', { name: 'Üye listesi' })
    expect(within(table).getByText('Elif Şahin')).toBeInTheDocument()
    expect(within(table).getByText('0532 111 22 33')).toBeInTheDocument()
  })

  it('staff close the entry of a member who forgot to scan out (P3-H4)', async () => {
    let inside = [
      {
        user_id: 9,
        full_name: 'Elif Şahin',
        facility_name: 'Kort 1',
        entered_at: '2027-01-05T15:00:00Z',
      },
    ]
    const api = openMembers(
      {
        'GET /api/v1/access/inside': () => inside,
        'POST /api/v1/access/members/:id/exit': () => {
          inside = []
          return jsonResponse(null, 200)
        },
      },
      [member(9, 'Elif Şahin'), member(10, 'Can Kaya')],
    )
    expect(await screen.findByText('İçeride: Kort 1')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Can Kaya: çıkış yap' })).not.toBeInTheDocument()
    // The photo stands only next to the members who are inside (#189).
    expect(screen.getAllByRole('img').map((img) => img.getAttribute('src'))).toEqual([
      '/api/v1/members/9/photo?v=0',
    ])

    await userEvent.click(screen.getByRole('button', { name: 'Elif Şahin: çıkış yap' }))
    const dialog = within(await screen.findByRole('dialog'))
    expect(dialog.getByText(/Kort 1 alanına 05.01.2027 18:00 girdi/)).toBeInTheDocument()
    await userEvent.click(dialog.getByRole('button', { name: 'Çıkış Yap' }))

    expect(await screen.findByText('Çıkış yapıldı: Elif Şahin.')).toBeInTheDocument()
    expect(posts(api.calls).map((call) => call.path)).toEqual(['/api/v1/access/members/9/exit'])
    await waitFor(() => expect(screen.queryByText('İçeride: Kort 1')).not.toBeInTheDocument())
  })

  it('shows why the exit was refused', async () => {
    const message = 'Üye şu an içeride görünmüyor.'
    openMembers({
      'GET /api/v1/access/inside': [
        {
          user_id: 9,
          full_name: 'Elif Şahin',
          facility_name: 'Kort 1',
          entered_at: '2027-01-05T15:00:00Z',
        },
      ],
      'POST /api/v1/access/members/:id/exit': apiError(409, 'CONFLICT', message),
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Elif Şahin: çıkış yap' }))
    const dialog = within(await screen.findByRole('dialog'))
    await userEvent.click(dialog.getByRole('button', { name: 'Çıkış Yap' }))

    expect(await dialog.findByText(message)).toBeInTheDocument()
  })

  it('edits name and phone, and shows a refused number at the field', async () => {
    const api = openMembers({
      'PATCH /api/v1/members/9': apiError(400, 'VALIDATION_ERROR', 'Geçersiz veri.', {
        details: { fields: { phone: 'Geçerli bir telefon numarası girin.' } },
      }),
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Elif Şahin: düzenle' }))
    const dialog = screen.getByRole('dialog', { name: 'Üyeyi Düzenle' })
    const name = within(dialog).getByLabelText('Ad Soyad')
    await userEvent.clear(name)
    await userEvent.type(name, 'Elif Yılmaz')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    expect(
      await within(dialog).findByText('Geçerli bir telefon numarası girin.'),
    ).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'PATCH')?.body).toEqual({
      full_name: 'Elif Yılmaz',
      phone: '0532 111 22 33',
    })
  })

  it('explains an empty list', async () => {
    openMembers({}, [])

    expect(await screen.findByText('Henüz üye yok')).toBeInTheDocument()
  })

  it('creates a member with a new person by default', async () => {
    const api = openMembers()
    const dialog = await openForm()

    await userEvent.click(dialog.getByRole('button', { name: 'Üyeyi Oluştur' }))

    expect(await screen.findByText('Üye hesabı oluşturuldu: Can Kaya.')).toBeInTheDocument()
    expect(posts(api.calls)[0].body).toEqual({
      full_name: 'Can Kaya',
      email: 'can@test.com',
      phone: '0532 111 22 33',
      password: 'Uye-Parola-2026',
    })
  })

  it('links an existing person only after one is chosen', async () => {
    const api = openMembers({
      'GET /api/v1/members/linkable-persons': [
        {
          person_id: 7,
          full_name: 'Can Kaya',
          person_type: 'SPORCU',
          team_unit: 'U19',
          phone: null,
        },
      ],
    })
    const dialog = await openForm()
    await userEvent.selectOptions(dialog.getByLabelText('Kişi kaydı'), 'existing')

    await userEvent.click(dialog.getByRole('button', { name: 'Üyeyi Oluştur' }))
    expect(await dialog.findByText('Bağlanacak kişiyi seçin.')).toBeInTheDocument()
    expect(posts(api.calls)).toEqual([])

    await userEvent.type(dialog.getByRole('searchbox', { name: 'Kişi ara' }), 'can')
    await dialog.findByRole('option', { name: 'Can Kaya · Sporcu · U19 · telefon eksik' })
    await userEvent.selectOptions(dialog.getByLabelText('Bağlanacak kişi'), '7')
    await userEvent.click(dialog.getByRole('button', { name: 'Üyeyi Oluştur' }))

    await waitFor(() => expect(posts(api.calls)[0]?.body).toMatchObject({ person_id: 7 }))
  })
})

describe('Üye in the staff screens', () => {
  const YONETICI = {
    user_id: 1,
    full_name: 'Ayşe Yılmaz',
    email: 'yonetici@stets.local',
    role: { role_id: 1, role_name: 'YONETICI' },
  }

  it('a member account is edited without sending a role', async () => {
    const api = open(
      '/kullanicilar',
      {
        'GET /api/v1/auth/me': YONETICI,
        'GET /api/v1/roles': [{ role_id: 1, role_name: 'YONETICI', description: null }],
        'GET /api/v1/users': { items: [member(9, 'Elif Şahin')], total: 1, page: 1, page_size: 20 },
        'PATCH /api/v1/users/:id': member(9, 'Elif Şahin'),
      },
      true,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'Elif Şahin: düzenle' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Kullanıcıyı Düzenle' }))

    expect(dialog.getByLabelText('Rol')).toBeDisabled()
    expect(dialog.getByLabelText('Rol')).toHaveDisplayValue('Üye')
    await userEvent.clear(dialog.getByLabelText('E-posta adresi'))
    await userEvent.type(dialog.getByLabelText('E-posta adresi'), 'elif@test.com')
    await userEvent.click(dialog.getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    await waitFor(() =>
      expect(api.calls.find((call) => call.method === 'PATCH')?.body).toEqual({
        full_name: 'Elif Şahin',
        email: 'elif@test.com',
      }),
    )
  })

  it('the Kişiler filter offers Üye and the list labels it', async () => {
    const person = {
      person_id: 109,
      full_name: 'Elif Şahin',
      person_type: 'UYE',
      team_unit: null,
      phone: '0532 111 22 33',
      is_active: true,
    }
    const api = open(
      '/zimmet',
      {
        'GET /api/v1/auth/me': YONETICI,
        'GET /api/v1/persons': { items: [person], total: 1, page: 1, page_size: 20 },
        'GET /api/v1/assignments': { items: [], total: 0, page: 1, page_size: 20 },
      },
      true,
    )

    await userEvent.selectOptions(await screen.findByLabelText('Filtre: Kişi türü'), 'Üye')

    await waitFor(() =>
      expect(api.calls.some((call) => call.query.get('person_type') === 'UYE')).toBe(true),
    )
    expect(await screen.findByText('Üye', { selector: 'span' })).toBeInTheDocument()
  })
})
