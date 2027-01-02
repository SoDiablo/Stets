import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { maintenanceTypeLabel } from '../../shared/labels/tr'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'
import { MAINTENANCE_TYPES, MAINTENANCE_TYPES_BY_AREA, maintenanceTypesFor } from './api'

const PAGE_LOAD = { timeout: 5000 }

const facility = (facility_id: number, name: string, area_type: string) => ({
  facility_id,
  name,
  facility_type: name,
  surface_type: null,
  location: null,
  capacity: 10,
  status: 'ACIK',
  area_type,
  parent_facility_id: null,
  qr_enabled: false,
})
const FACILITIES = {
  items: [
    facility(1, 'Çim Saha', 'HALI_SAHA'),
    facility(2, 'Tenis Kortu', 'TENIS'),
    facility(3, 'Kapalı Havuz', 'YUZME_HAVUZU'),
  ],
  total: 3,
  page: 1,
  page_size: 100,
}
// A grass plan on a tennis court, made before #131.
const OLD_PLAN = {
  plan_id: 21,
  facility_id: 2,
  facility_name: 'Tenis Kortu',
  maintenance_type: 'BICME',
  period_days: 14,
  last_date: null,
  next_date: '2027-01-20',
  is_active: true,
  due_state: 'PLANLANDI',
}

function openMaintenance(routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 3,
      full_name: 'Selin Öztürk',
      email: 'teknik@stets.local',
      role: { role_id: 3, role_name: 'TEKNIK_PERSONEL' },
    },
    'GET /api/v1/facilities': FACILITIES,
    'GET /api/v1/facilities/:id': ({ params }: ApiCall) =>
      FACILITIES.items.find((item) => item.facility_id === Number(params.id)),
    'GET /api/v1/maintenance-plans': { items: [OLD_PLAN], total: 1, page: 1, page_size: 20 },
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/bakim')
  render(<App />)
  return api
}

const optionTexts = (select: HTMLElement) =>
  within(select)
    .getAllByRole('option')
    .map((option) => option.textContent)

async function openPlanForm() {
  await screen.findByRole('table', { name: 'Bakım planları' }, PAGE_LOAD)
  await userEvent.click(screen.getByRole('button', { name: 'Bakım Planı Ekle' }))
  const dialog = await screen.findByRole('dialog', { name: 'Bakım Planı Ekle' })
  await waitFor(() =>
    expect(within(dialog).getByRole('option', { name: 'Tenis Kortu' })).toBeInTheDocument(),
  )
  return dialog
}

describe('maintenanceTypesFor (P3-Hi2, #131)', () => {
  it('follows the approved mapping', () => {
    expect(MAINTENANCE_TYPES_BY_AREA).toEqual({
      HALI_SAHA: ['BICME', 'HAVALANDIRMA', 'GUBRELEME', 'SULAMA', 'CIM_EKIMI', 'ILACLAMA'],
      TENIS: ['ZEMIN_TEMIZLIGI', 'CIZGI_ZEMIN_BOYAMA', 'FILE_KONTROLU'],
      BASKETBOL: ['ZEMIN_TEMIZLIGI', 'CIZGI_ZEMIN_BOYAMA', 'POTA_KONTROLU'],
      VOLEYBOL: ['ZEMIN_TEMIZLIGI', 'CIZGI_ZEMIN_BOYAMA', 'FILE_KONTROLU'],
      YUZME_HAVUZU: ['SU_ANALIZI', 'FILTRE_TEMIZLIGI', 'HIJYEN_DEZENFEKSIYON'],
      FITNESS: ['CIHAZ_BAKIMI', 'HIJYEN_DEZENFEKSIYON'],
      SOYUNMA_ODASI: ['HIJYEN_DEZENFEKSIYON', 'TESISAT_KONTROLU'],
      DUS: ['HIJYEN_DEZENFEKSIYON', 'TESISAT_KONTROLU'],
      ORTAK_ALAN: ['HIJYEN_DEZENFEKSIYON', 'TESISAT_KONTROLU'],
    })
  })

  it('offers nothing for an unknown area and keeps an older plan type', () => {
    expect(maintenanceTypesFor(undefined)).toEqual([])
    expect(maintenanceTypesFor('FITNESS', 'BICME')).toEqual([
      'BICME',
      'CIHAZ_BAKIMI',
      'HIJYEN_DEZENFEKSIYON',
    ])
    expect(maintenanceTypesFor('FITNESS', 'CIHAZ_BAKIMI')).toEqual([
      'CIHAZ_BAKIMI',
      'HIJYEN_DEZENFEKSIYON',
    ])
  })

  it('has a Turkish label for every type', () => {
    expect(MAINTENANCE_TYPES).toHaveLength(15)
    expect(maintenanceTypeLabel.SU_ANALIZI).toBe('Su Analizi (Klor / pH)')
    expect(maintenanceTypeLabel.CIZGI_ZEMIN_BOYAMA).toBe('Çizgi / Zemin Boyama')
    expect(maintenanceTypeLabel.HIJYEN_DEZENFEKSIYON).toBe('Hijyen / Dezenfeksiyon')
    for (const type of MAINTENANCE_TYPES) expect(maintenanceTypeLabel[type]).toBeTruthy()
  })
})

describe('Bakım Planı Ekle: alan türüne göre bakım türleri (P3-Hi2, #131)', () => {
  it('asks for the area first, then lists only its types', async () => {
    openMaintenance()
    const dialog = await openPlanForm()

    const type = within(dialog).getByLabelText('Bakım türü')
    expect(type).toBeDisabled()
    expect(optionTexts(type)).toEqual(['Önce saha seçin'])

    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '2')
    expect(optionTexts(type)).toEqual([
      'Bakım türü seçin',
      'Zemin Temizliği',
      'Çizgi / Zemin Boyama',
      'File Kontrolü',
    ])
  })

  it('a type of the previous area is cleared when the area changes', async () => {
    openMaintenance()
    const dialog = await openPlanForm()

    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '2')
    await userEvent.selectOptions(within(dialog).getByLabelText('Bakım türü'), 'FILE_KONTROLU')
    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '3')

    const type = within(dialog).getByLabelText('Bakım türü')
    await waitFor(() => expect(type).toHaveValue(''))
    expect(optionTexts(type)).toEqual([
      'Bakım türü seçin',
      'Su Analizi (Klor / pH)',
      'Filtre Temizliği',
      'Hijyen / Dezenfeksiyon',
    ])
  })

  it('sends a new type and shows the Turkish server message at the field', async () => {
    const message =
      'Bu bakım türü bu alanın türüne uygun değil. Uygun türler: Su Analizi (Klor / pH).'
    const api = openMaintenance({
      'POST /api/v1/maintenance-plans': apiError(
        400,
        'VALIDATION_ERROR',
        'Girilen bilgiler geçersiz.',
        {
          details: { fields: { maintenance_type: message } },
        },
      ),
    })
    const dialog = await openPlanForm()

    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '3')
    await userEvent.selectOptions(within(dialog).getByLabelText('Bakım türü'), 'SU_ANALIZI')
    await userEvent.type(within(dialog).getByLabelText('Periyot (gün)'), '7')
    await userEvent.type(within(dialog).getByLabelText('İlk planlı bakım tarihi'), '20.01.2027')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Planı Ekle' }))

    expect(await within(dialog).findByText(message)).toBeInTheDocument()
    const sent = api.calls.find((call) => call.method === 'POST')
    expect(sent?.body).toMatchObject({ facility_id: 3, maintenance_type: 'SU_ANALIZI' })
  })

  it('the list filter still offers every type', async () => {
    openMaintenance()
    await screen.findByRole('table', { name: 'Bakım planları' }, PAGE_LOAD)

    const filter = screen.getByLabelText('Bakım türü')
    expect(optionTexts(filter)).toHaveLength(MAINTENANCE_TYPES.length + 1)
    expect(optionTexts(filter)).toContain('Tesisat Kontrolü')
  })
})

describe('Bakım Kaydı Ekle: alan türüne göre işlemler (P3-Hi2, #131)', () => {
  it("a record for an older plan keeps the plan's type next to the area's types", async () => {
    openMaintenance()
    const table = await screen.findByRole('table', { name: 'Bakım planları' }, PAGE_LOAD)
    await userEvent.click(
      within(table).getByRole('button', { name: 'Tenis Kortu Biçme: bakım kaydet' }),
    )
    const dialog = await screen.findByRole('dialog', { name: 'Bakım Kaydı Ekle' })

    const action = within(dialog).getByLabelText('İşlem')
    await waitFor(() => expect(optionTexts(action)).toContain('Zemin Temizliği'))
    expect(optionTexts(action)).toEqual([
      'İşlem seçin',
      'Biçme',
      'Zemin Temizliği',
      'Çizgi / Zemin Boyama',
      'File Kontrolü',
      'Diğer (onarım vb.)',
    ])
    expect(action).toHaveValue('BICME')
  })

  it('a record for a chosen area lists only that area type', async () => {
    openMaintenance()
    await screen.findByRole('table', { name: 'Bakım planları' }, PAGE_LOAD)
    await userEvent.click(screen.getByRole('button', { name: 'Bakım Kaydı Ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Bakım Kaydı Ekle' })
    await waitFor(() =>
      expect(within(dialog).getByRole('option', { name: 'Kapalı Havuz' })).toBeInTheDocument(),
    )

    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '3')

    const action = within(dialog).getByLabelText('İşlem')
    await waitFor(() => expect(optionTexts(action)).toContain('Su Analizi (Klor / pH)'))
    expect(optionTexts(action)).not.toContain('Biçme')
    expect(optionTexts(action)).toContain('Diğer (onarım vb.)')
  })
})
