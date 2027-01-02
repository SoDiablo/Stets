import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from '../../app/App'
import type { RoleName } from '../../shared/labels/tr'
import { apiError, jsonResponse, mockApi, type RouteHandler } from '../../test/api-mock'
import * as camera from './camera'

const ROLE_IDS: Record<RoleName, number> = {
  YONETICI: 1,
  DEPO_SORUMLUSU: 2,
  TEKNIK_PERSONEL: 3,
  UYE: 4,
}
const stopTrack = vi.fn()

/** What the camera sees now; null = no QR in the picture. */
let picture: string | null = null

beforeEach(() => {
  picture = null
  stopTrack.mockClear()
  vi.spyOn(camera, 'openCamera').mockImplementation(async () => {
    return { getTracks: () => [{ stop: stopTrack }] } as unknown as MediaStream
  })
  vi.spyOn(camera, 'readFrame').mockImplementation(() => picture)
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: { enumerateDevices: async () => [] },
  })
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

function open(path: string, role: RoleName, routes: Record<string, unknown> = {}) {
  const mock = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 9,
      full_name: 'Test Kullanıcı',
      email: 'test@test.local',
      role: { role_id: ROLE_IDS[role], role_name: role },
    },
    ...routes,
  } as unknown as Record<string, RouteHandler>)
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return mock
}
const posts = (mock: ReturnType<typeof open>) => mock.calls.filter((c) => c.method === 'POST')

const ACCEPTED = {
  accepted: true,
  reason: null,
  direction: 'GIRIS',
  facility_name: 'Tenis Kortu 1',
  member_name: 'Elif Şahin',
}
const REFUSED = { ...ACCEPTED, accepted: false, reason: 'QR kodunun süresi doldu.' }
const AREAS = [
  {
    facility_id: 4,
    name: 'Tenis Kortu 1',
    entry: { point_id: 1, created_at: '2027-01-02T09:00:00Z' },
    exit: null,
  },
]

describe('QR Okut', () => {
  it('sends the scanned gate code once and shows the answer', async () => {
    const mock = open('/qr-okut', 'UYE', { 'POST /api/v1/access/scan': ACCEPTED })
    await screen.findByLabelText('Kamera görüntüsü')

    picture = 'K-abc'

    expect(await screen.findByText('Giriş onaylandı')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Tenis Kortu 1')
    expect(posts(mock).map((call) => call.body)).toEqual([{ code: 'K-abc' }])
    expect(stopTrack).toHaveBeenCalled() // the camera is off while the answer is shown

    picture = null
    await userEvent.click(screen.getByRole('button', { name: 'Yeni kod okut' }))
    expect(await screen.findByLabelText('Kamera görüntüsü')).toBeInTheDocument()
  })

  it('shows why a code was refused', async () => {
    open('/qr-okut', 'UYE', {
      'POST /api/v1/access/scan': { ...REFUSED, reason: 'Bu kapı kodu artık geçerli değil.' },
    })
    picture = 'K-eski'

    expect(await screen.findByText('Reddedildi')).toBeInTheDocument()
    expect(screen.getByText('Bu kapı kodu artık geçerli değil.')).toBeInTheDocument()
  })

  it('explains a refused camera permission and offers "QR Oluştur"', async () => {
    vi.mocked(camera.openCamera).mockRejectedValue(new DOMException('no', 'NotAllowedError'))
    open('/qr-okut', 'UYE')

    expect(await screen.findByText(/Kamera izni verilmedi/)).toBeInTheDocument()
    expect(
      within(screen.getByRole('main')).getByRole('link', { name: 'QR Oluştur' }),
    ).toHaveAttribute('href', '/qr-olustur')
  })

  it.each([
    ['NotFoundError', /kamera bulunamadı/],
    ['NotReadableError', /başka bir uygulama/],
    ['TypeError', /HTTPS/],
  ])('has a message for %s', (name, text) => {
    expect(camera.cameraErrorText(new DOMException('', name))).toMatch(text)
  })
})

describe('QR Oluştur', () => {
  it('shows the QR and renews it before it ends', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let number = 0
    const mock = open('/qr-olustur', 'UYE', {
      'GET /api/v1/access/my-qr': () => ({ svg: `<svg id="${++number}"/>`, expires_in: 30 }),
    })
    const image = await screen.findByRole('img', { name: /QR kodunuz/ })
    expect(image.getAttribute('src')).toContain(encodeURIComponent('<svg id="1"/>'))
    const count = () => mock.calls.filter((c) => c.path === '/api/v1/access/my-qr').length
    expect(count()).toBe(1)

    await act(() => vi.advanceTimersByTimeAsync(28_500))

    expect(count()).toBe(2)
    expect(screen.getByRole('img', { name: /QR kodunuz/ }).getAttribute('src')).toContain(
      encodeURIComponent('<svg id="2"/>'),
    )
  })

  it('never shows an expired code when renewing fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let first = true
    open('/qr-olustur', 'UYE', {
      'GET /api/v1/access/my-qr': () => {
        if (!first) return apiError(400, 'X', 'Sunucu yanıt vermedi.')
        first = false
        return { svg: '<svg/>', expires_in: 30 }
      },
    })
    await screen.findByRole('img', { name: /QR kodunuz/ })

    await act(() => vi.advanceTimersByTimeAsync(31_000))

    expect(screen.queryByRole('img', { name: /QR kodunuz/ })).not.toBeInTheDocument()
    expect(await screen.findByText('Sunucu yanıt vermedi.')).toBeInTheDocument()
  })
})

describe('QR Kapıları', () => {
  it('creates a missing code at once and asks before replacing one', async () => {
    const mock = open('/kapilar', 'TEKNIK_PERSONEL', {
      'GET /api/v1/access/areas': AREAS,
      'POST /api/v1/access/areas/:id/points': jsonResponse(
        { point_id: 2, created_at: '2027-01-02T10:00:00Z' },
        201,
      ),
    })

    await userEvent.click(await screen.findByRole('button', { name: 'Kod Oluştur' }))
    await waitFor(() => expect(posts(mock)).toHaveLength(1))
    expect(posts(mock)[0]).toMatchObject({
      path: '/api/v1/access/areas/4/points',
      body: { direction: 'CIKIS' },
    })

    await userEvent.click(await screen.findByRole('button', { name: 'Kodu Yenile' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Kapı kodu yenilensin mi?' }))
    expect(posts(mock)).toHaveLength(1)
    await userEvent.click(dialog.getByRole('button', { name: 'Kodu Yenile' }))
    await waitFor(() => expect(posts(mock)[1]?.body).toEqual({ direction: 'GIRIS' }))
  })

  it('explains an empty list', async () => {
    open('/kapilar', 'YONETICI', { 'GET /api/v1/access/areas': [] })

    expect(await screen.findByText('QR etkin alan yok')).toBeInTheDocument()
  })
})

describe('Kapı Okuyucu', () => {
  const start = async () =>
    userEvent.click(await screen.findByRole('button', { name: 'Okuyucuyu Başlat' }))

  it('reads one member after the other and goes on by itself', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    let answer: object = ACCEPTED
    const mock = open('/kapilar/okuyucu/4/GIRIS', 'TEKNIK_PERSONEL', {
      'GET /api/v1/access/areas': AREAS,
      'POST /api/v1/access/reader/scan': () => answer,
    })
    await user.click(await screen.findByRole('button', { name: 'Okuyucuyu Başlat' }))
    await screen.findByLabelText('Kamera görüntüsü')

    picture = 'U.1'
    expect(await screen.findByText('Kapı açıldı')).toBeInTheDocument()
    expect(screen.getByText('Elif Şahin')).toBeInTheDocument()

    // The member still holds the phone up: no second attempt with the same code.
    await act(() => vi.advanceTimersByTimeAsync(6000))
    expect(screen.queryByText('Kapı açıldı')).not.toBeInTheDocument()
    expect(posts(mock)).toHaveLength(1)

    // Refused too: staff compare the face, the name and the masked phone (#189).
    answer = { ...REFUSED, member_user_id: 9, member_phone: '0532 *** ** 12' }
    picture = 'U.2'
    expect(await screen.findByText('Reddedildi')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /fotoğraf$/ })).toHaveAttribute(
      'src',
      '/api/v1/members/9/photo?v=0',
    )
    expect(screen.getByText('0532 *** ** 12')).toBeInTheDocument()
    expect(screen.getByText('QR kodunun süresi doldu.')).toBeInTheDocument()
    expect(posts(mock).map((call) => call.body)).toEqual([
      { facility_id: 4, direction: 'GIRIS', code: 'U.1' },
      { facility_id: 4, direction: 'GIRIS', code: 'U.2' },
    ])
  })

  it('stays red when the server cannot answer', async () => {
    open('/kapilar/okuyucu/4/CIKIS', 'YONETICI', {
      'GET /api/v1/access/areas': AREAS,
      'POST /api/v1/access/reader/scan': apiError(409, 'CONFLICT', 'QR ile giriş kapalı.'),
    })
    await start()
    picture = 'U.1'

    expect(await screen.findByText('Reddedildi')).toBeInTheDocument()
    expect(screen.getByText('QR ile giriş kapalı.')).toBeInTheDocument()
  })

  it('stops the camera on "Okuyucudan Çık"', async () => {
    open('/kapilar/okuyucu/4/GIRIS', 'YONETICI', { 'GET /api/v1/access/areas': AREAS })
    await start()
    await screen.findByLabelText('Kamera görüntüsü')
    await waitFor(() => expect(camera.openCamera).toHaveBeenCalledWith('user', ''))

    await userEvent.click(screen.getByRole('button', { name: 'Okuyucudan Çık' }))

    expect(screen.queryByLabelText('Kamera görüntüsü')).not.toBeInTheDocument()
    expect(stopTrack).toHaveBeenCalled()
  })

  it.each(['/kapilar/okuyucu/99/GIRIS', '/kapilar/okuyucu/4/YANLIS'])(
    'an unknown gate is explained: %s',
    async (path) => {
      open(path, 'YONETICI', { 'GET /api/v1/access/areas': AREAS })

      expect(await screen.findByText('Kapı bulunamadı')).toBeInTheDocument()
    },
  )
})

describe("Erişim QR'ı (Üyeler)", () => {
  const PASS = {
    pass_id: 3,
    member_name: 'Elif Şahin',
    valid_from: '2027-01-05T15:00:00Z',
    valid_until: '2027-01-05T18:00:00Z',
    max_uses: 1,
    svg: '<svg/>',
  }
  async function openForm(reservations: object[] = []) {
    const mock = open('/uyeler', 'TEKNIK_PERSONEL', {
      'GET /api/v1/members': {
        items: [
          {
            user_id: 21,
            full_name: 'Elif Şahin',
            email: 'elif@test.local',
            phone: '0532 111 22 33',
            person_id: 5,
            role: { role_id: 4, role_name: 'UYE' },
            is_active: true,
            locked_until: null,
            created_at: '2027-01-02T09:00:00Z',
          },
        ],
        total: 1,
        page: 1,
        page_size: 20,
      },
      'GET /api/v1/access/members/:id/reservations': reservations,
      'POST /api/v1/access/passes': jsonResponse(PASS, 201),
    })
    await userEvent.click(await screen.findByRole('button', { name: "Elif Şahin: erişim QR'ı" }))
    const dialog = within(await screen.findByRole('dialog', { name: "Erişim QR'ı: Elif Şahin" }))
    return { mock, dialog }
  }

  it('creates a QR for a time range and shows it', async () => {
    const { mock, dialog } = await openForm()

    await userEvent.selectOptions(dialog.getByLabelText('Kullanım hakkı'), '4')
    await userEvent.click(dialog.getByRole('button', { name: 'QR Oluştur' }))

    expect(await screen.findByRole('img', { name: "Elif Şahin için erişim QR'ı" })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Yazdır (PDF)' })).toBeInTheDocument()
    const body = posts(mock)[0].body as Record<string, string>
    expect(body).toMatchObject({ member_user_id: 21, max_uses: 4 })
    expect(Date.parse(body.valid_until) - Date.parse(body.valid_from)).toBe(3 * 3_600_000)
  })

  it('binds the QR to a reservation', async () => {
    const { mock, dialog } = await openForm([
      {
        reservation_id: 7,
        facility_name: 'Tenis Kortu 1',
        starts_at: '2027-01-05T15:00:00Z',
        ends_at: '2027-01-05T16:00:00Z',
      },
    ])
    await dialog.findByRole('option', { name: /Randevu: Tenis Kortu 1/ })

    await userEvent.selectOptions(dialog.getByLabelText('Geçerlilik'), '7')
    await userEvent.click(dialog.getByRole('button', { name: 'QR Oluştur' }))

    await waitFor(() =>
      expect(posts(mock)[0]?.body).toEqual({ member_user_id: 21, max_uses: 1, reservation_id: 7 }),
    )
  })

  it('checks the time range before asking the server', async () => {
    const { mock, dialog } = await openForm()
    const until = dialog.getByLabelText('Bitiş')

    await userEvent.clear(until)
    await userEvent.type(until, '01.01.2020 10:00')
    await userEvent.click(dialog.getByRole('button', { name: 'QR Oluştur' }))

    expect(await dialog.findByText('Bitiş, başlangıçtan sonra olmalıdır.')).toBeInTheDocument()
    expect(posts(mock)).toEqual([])
  })
})
