import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'

type Role = 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL'
const ROLE_IDS: Record<Role, number> = { YONETICI: 1, DEPO_SORUMLUSU: 2, TEKNIK_PERSONEL: 3 }

function me(role: Role) {
  return {
    user_id: 1,
    full_name: 'Zeynep Arslan',
    email: 'kullanici@stets.local',
    role: { role_id: ROLE_IDS[role], role_name: role },
  }
}

function facility(id: number, name: string, status = 'ACIK', extra: object = {}) {
  return {
    facility_id: id,
    name,
    facility_type: 'Futbol Sahası',
    surface_type: 'Doğal Çim',
    location: 'Kuzey Blok',
    capacity: 22,
    status,
    ...extra,
  }
}

const FACILITIES = [
  facility(1, 'Ana Saha'),
  facility(2, 'Yan Saha', 'BAKIMDA'),
  facility(3, 'Tenis Kortu', 'ARIZALI', { capacity: null, location: null }),
  facility(4, 'Eski Salon', 'KAPALI'),
]

function page(items: unknown[]) {
  return { items, total: items.length, page: 1, page_size: 20 }
}

function openFacilities(role: Role = 'YONETICI', routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': me(role),
    'GET /api/v1/facilities': page(FACILITIES),
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/sahalar')
  render(<App />)
  return api
}

const listCalls = (calls: ApiCall[]) =>
  calls.filter((call) => call.method === 'GET' && call.path === '/api/v1/facilities')

// The page is loaded lazily (one chunk per screen); under a parallel test run the first load can
// take longer than the default 1 s, so the first wait for it gets more time.
const PAGE_LOAD = { timeout: 5000 }

const table = () => screen.findByRole('table', { name: 'Saha listesi' }, PAGE_LOAD)

function row(name: string) {
  const list = screen.getByRole('table', { name: 'Saha listesi' })
  return within(list).getByText(name).closest('tr') as HTMLElement
}

describe('Saha Yönetimi list (FR-24, FR-26)', () => {
  it('shows every facility with its Turkish status label and a link to the detail page', async () => {
    openFacilities()
    const list = await table()

    expect(
      within(list)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Saha', 'Zemin', 'Kapasite', 'Konum', 'Durum', 'İşlemler'])
    expect(within(row('Ana Saha')).getByText('Kullanıma Açık')).toBeInTheDocument()
    expect(within(row('Yan Saha')).getByText('Bakımda')).toBeInTheDocument()
    expect(within(row('Tenis Kortu')).getByText('Arızalı')).toBeInTheDocument()
    expect(within(row('Eski Salon')).getByText('Kullanıma Kapalı')).toBeInTheDocument()
    expect(within(row('Ana Saha')).getByText('22 kişi')).toBeInTheDocument()
    expect(within(row('Ana Saha')).getByRole('link', { name: 'Ana Saha' })).toHaveAttribute(
      'href',
      '/sahalar/1',
    )
    expect(screen.queryByRole('button', { name: /sil/i })).not.toBeInTheDocument()
  })

  it('"Yalnız kullanıma uygun sahalar" asks only for available facilities', async () => {
    const api = openFacilities('DEPO_SORUMLUSU')
    await table()

    await userEvent.click(screen.getByRole('checkbox', { name: 'Yalnız kullanıma uygun sahalar' }))

    await waitFor(() =>
      expect(listCalls(api.calls).at(-1)?.query.get('available_only')).toBe('true'),
    )
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Durum' }), 'BAKIMDA')
    await waitFor(() => expect(listCalls(api.calls).at(-1)?.query.get('status')).toBe('BAKIMDA'))
  })

  it('searches after typing stops', async () => {
    const api = openFacilities()
    await table()

    await userEvent.type(screen.getByRole('searchbox', { name: 'Saha ara' }), 'ışık')

    await waitFor(() => expect(listCalls(api.calls).at(-1)?.query.get('q')).toBe('ışık'))
  })

  it('Depo Sorumlusu only reads: no "Yeni Saha", no row actions', async () => {
    openFacilities('DEPO_SORUMLUSU')
    const list = await table()

    expect(screen.queryByRole('button', { name: 'Yeni Saha' })).not.toBeInTheDocument()
    expect(within(list).queryByRole('columnheader', { name: 'İşlemler' })).not.toBeInTheDocument()
  })

  it('Teknik Personel changes the status but does not define facilities (BR-17)', async () => {
    openFacilities('TEKNIK_PERSONEL')
    await table()

    expect(screen.queryByRole('button', { name: 'Yeni Saha' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Ana Saha: düzenle' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ana Saha: durumu değiştir' })).toBeInTheDocument()
  })

  it('no facilities yet: the empty state offers "Yeni Saha" to the Yönetici', async () => {
    openFacilities('YONETICI', { 'GET /api/v1/facilities': page([]) })

    expect(await screen.findByText('Henüz saha yok', {}, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Yeni Saha' })).toHaveLength(2)
  })

  it('a failed list shows the error state with "Tekrar Dene"', async () => {
    let fail = true
    openFacilities('YONETICI', {
      'GET /api/v1/facilities': () =>
        fail ? apiError(500, 'INTERNAL_ERROR', 'Beklenmeyen bir hata oluştu.') : page(FACILITIES),
    })

    expect(await screen.findByText('Liste yüklenemedi', {}, PAGE_LOAD)).toBeInTheDocument()
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Tekrar Dene' }))

    expect(await table()).toBeInTheDocument()
  })
})

describe('Yeni Saha / Sahayı Düzenle (FR-23)', () => {
  it('checks the fields before calling the server', async () => {
    const api = openFacilities()
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Yeni Saha' }))
    const dialog = await screen.findByRole('dialog', { name: 'Yeni Saha' })
    await userEvent.type(within(dialog).getByLabelText('Kapasite (kişi)'), '0')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sahayı Ekle' }))

    expect(await within(dialog).findByText('Saha adı zorunludur.')).toBeInTheDocument()
    expect(within(dialog).getByText('Saha türü zorunludur.')).toBeInTheDocument()
    expect(within(dialog).getByText("Kapasite 0'dan büyük olmalıdır.")).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Saha adı')).toHaveFocus()
    expect(api.calls.filter((call) => call.method === 'POST')).toEqual([])
  })

  it('creates the facility, reports it and reloads the list', async () => {
    const api = openFacilities('YONETICI', {
      'POST /api/v1/facilities': ({ body }: ApiCall) => ({
        facility_id: 9,
        status: 'ACIK',
        ...(body as object),
      }),
    })
    await table()
    const loads = listCalls(api.calls).length

    await userEvent.click(screen.getByRole('button', { name: 'Yeni Saha' }))
    const dialog = await screen.findByRole('dialog', { name: 'Yeni Saha' })
    await userEvent.type(within(dialog).getByLabelText('Saha adı'), '  Spor   Salonu ')
    await userEvent.type(within(dialog).getByLabelText('Saha türü'), 'Kapalı Salon')
    await userEvent.type(within(dialog).getByLabelText('Kapasite (kişi)'), '30')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sahayı Ekle' }))

    expect(await screen.findByText('Saha eklendi: Spor Salonu.')).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      name: 'Spor Salonu',
      facility_type: 'Kapalı Salon',
      surface_type: null,
      location: null,
      capacity: 30,
    })
    await waitFor(() => expect(listCalls(api.calls).length).toBeGreaterThan(loads))
  })

  it('a used name is shown at the name field and keeps the form filled', async () => {
    const message = 'Bu adla kayıtlı bir saha zaten var.'
    openFacilities('YONETICI', {
      'POST /api/v1/facilities': apiError(409, 'CONFLICT', message, {
        details: { fields: { name: message } },
      }),
    })
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Yeni Saha' }))
    const dialog = await screen.findByRole('dialog', { name: 'Yeni Saha' })
    await userEvent.type(within(dialog).getByLabelText('Saha adı'), 'Ana Saha')
    await userEvent.type(within(dialog).getByLabelText('Saha türü'), 'Futbol Sahası')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sahayı Ekle' }))

    expect(await within(dialog).findByText(message)).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Saha adı')).toHaveAttribute('aria-invalid', 'true')
    expect(within(dialog).getByLabelText('Saha türü')).toHaveValue('Futbol Sahası')
  })

  it('edits a facility with its current values filled in', async () => {
    const api = openFacilities('YONETICI', {
      'PATCH /api/v1/facilities/:id': ({ body }: ApiCall) => ({
        ...FACILITIES[0],
        ...(body as object),
      }),
    })
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Ana Saha: düzenle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Sahayı Düzenle' })
    expect(within(dialog).getByLabelText('Saha adı')).toHaveValue('Ana Saha')
    const capacity = within(dialog).getByLabelText('Kapasite (kişi)')
    await userEvent.clear(capacity)
    await userEvent.type(capacity, '24')
    await userEvent.clear(within(dialog).getByLabelText('Konum'))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    expect(await screen.findByText('Değişiklikler kaydedildi: Ana Saha.')).toBeInTheDocument()
    const patch = api.calls.find((call) => call.method === 'PATCH')!
    expect(patch.path).toBe('/api/v1/facilities/1')
    expect(patch.body).toMatchObject({ capacity: 24, location: null })
    expect(patch.body).not.toHaveProperty('status')
  })
})

describe('Durumu Değiştir (FR-25, BR-12)', () => {
  it('needs a new status and a reason before calling the server', async () => {
    const api = openFacilities('TEKNIK_PERSONEL')
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Ana Saha: durumu değiştir' }))
    const dialog = await screen.findByRole('dialog', { name: 'Durumu Değiştir' })
    const choices = within(within(dialog).getByLabelText('Yeni durum'))
      .getAllByRole('option')
      .map((option) => option.textContent)
    expect(choices).toEqual(['Durum seçin', 'Bakımda', 'Arızalı', 'Kullanıma Kapalı'])

    await userEvent.selectOptions(within(dialog).getByLabelText('Yeni durum'), 'BAKIMDA')
    await userEvent.type(within(dialog).getByLabelText('Gerekçe'), '   ')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Durumu Değiştir' }))

    expect(
      await within(dialog).findByText('Durum değişikliği için gerekçe yazın.'),
    ).toBeInTheDocument()
    expect(api.calls.filter((call) => call.method === 'POST')).toEqual([])
  })

  it('sends the status with the reason and reports the new status', async () => {
    const api = openFacilities('TEKNIK_PERSONEL', {
      'POST /api/v1/facilities/:id/status': ({ body }: ApiCall) => ({
        ...FACILITIES[0],
        status: (body as { status: string }).status,
      }),
    })
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Ana Saha: durumu değiştir' }))
    const dialog = await screen.findByRole('dialog', { name: 'Durumu Değiştir' })
    await userEvent.selectOptions(within(dialog).getByLabelText('Yeni durum'), 'BAKIMDA')
    await userEvent.type(within(dialog).getByLabelText('Gerekçe'), ' Çim ekimi ')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Durumu Değiştir' }))

    expect(await screen.findByText('Ana Saha durumu değiştirildi: Bakımda.')).toBeInTheDocument()
    const post = api.calls.find((call) => call.method === 'POST')!
    expect(post.path).toBe('/api/v1/facilities/1/status')
    expect(post.body).toEqual({ status: 'BAKIMDA', reason: 'Çim ekimi' })
  })

  it('a blocked reopening shows the BR-12 message at the top of the form', async () => {
    const message = 'Sahada kapatılmamış arıza kaydı var. Arıza çözülmeden saha kullanıma açılamaz.'
    openFacilities('YONETICI', {
      'POST /api/v1/facilities/:id/status': apiError(409, 'BUSINESS_RULE', message, {
        rule: 'BR-12',
      }),
    })
    await table()

    await userEvent.click(screen.getByRole('button', { name: 'Tenis Kortu: durumu değiştir' }))
    const dialog = await screen.findByRole('dialog', { name: 'Durumu Değiştir' })
    await userEvent.selectOptions(within(dialog).getByLabelText('Yeni durum'), 'ACIK')
    await userEvent.type(within(dialog).getByLabelText('Gerekçe'), 'Onarıldı')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Durumu Değiştir' }))

    const alert = await within(dialog).findByRole('alert')
    expect(alert).toHaveTextContent('Durum değiştirilemedi.')
    expect(alert).toHaveTextContent(message)
    expect(alert).toHaveTextContent('BR-12')
    expect(within(dialog).getByLabelText('Gerekçe')).toHaveValue('Onarıldı')
  })
})
