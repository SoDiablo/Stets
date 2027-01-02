import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../../shared/ui/Toast'
import { apiError, jsonResponse, mockApi, type RouteHandler } from '../../test/api-mock'
import { PhotoEditor } from './MemberPhoto'

const NAME = 'Elif Şahin'
const photo = () => screen.getByRole('img', { name: `${NAME}, fotoğraf` })

function open(routes: Record<string, unknown>) {
  const api = mockApi(routes as Record<string, RouteHandler>)
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <PhotoEditor path="/me/photo" name={NAME} consent="Onay veriyorum" />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return api
}

describe('Member photo (#189)', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('without a photo the initials are shown and nothing can be removed', () => {
    open({})
    expect(photo().getAttribute('src')).toMatch(/^\/api\/v1\/me\/photo\?v=/)

    fireEvent.error(photo())

    expect(screen.queryByRole('img')).not.toBeInTheDocument()
    expect(screen.getByText('EŞ')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Fotoğraf yükle' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Fotoğrafı kaldır' })).not.toBeInTheDocument()
  })

  it('sends the file as it is and shows the new photo', async () => {
    const api = open({ 'POST /api/v1/me/photo': jsonResponse(null, 204) })
    fireEvent.error(photo())
    const file = new File(['x'], 'ben.png', { type: 'image/png' })

    await userEvent.click(screen.getByLabelText('Onay veriyorum'))
    await userEvent.upload(screen.getByLabelText('Fotoğraf dosyası'), file)

    expect(await screen.findByText('Fotoğraf kaydedildi.')).toBeInTheDocument()
    expect(api.calls.map((call) => call.body)).toEqual([file])
    expect(api.calls[0].query.get('consent')).toBe('true')
    fireEvent.load(photo())
    // The next picture needs a new consent; removing one does not.
    expect(screen.getByLabelText('Onay veriyorum')).not.toBeChecked()
    expect(screen.getByRole('button', { name: 'Fotoğrafı değiştir' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Fotoğrafı kaldır' })).toBeEnabled()
  })

  it('makes a large phone picture smaller before it is sent', async () => {
    const drawn = vi.fn()
    const size = { width: 0, height: 0 }
    vi.stubGlobal('createImageBitmap', () => Promise.resolve({ width: 4000, height: 3000 }))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      drawImage: drawn,
    } as unknown as never)
    const small = new Blob(['k'], { type: 'image/jpeg' })
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (
      this: HTMLCanvasElement,
      done,
    ) {
      Object.assign(size, { width: this.width, height: this.height })
      done(small)
    })
    const api = open({ 'POST /api/v1/me/photo': jsonResponse(null, 204) })
    const file = new File([new Uint8Array(3 * 1024 * 1024)], 'ben.jpg', { type: 'image/jpeg' })

    await userEvent.click(screen.getByLabelText('Onay veriyorum'))
    await userEvent.upload(screen.getByLabelText('Kamera fotoğrafı'), file)

    expect(await screen.findByText('Fotoğraf kaydedildi.')).toBeInTheDocument()
    expect(size).toEqual({ width: 1024, height: 768 })
    expect(api.calls.map((call) => call.body)).toEqual([small])
    vi.restoreAllMocks()
  })

  it('shows why a file was refused, and removes a photo', async () => {
    const message = 'Yalnızca JPEG, PNG veya WebP fotoğraf yüklenebilir.'
    const api = open({
      'POST /api/v1/me/photo': apiError(400, 'VALIDATION_ERROR', message),
      'POST /api/v1/me/photo/remove': jsonResponse(null, 204),
    })
    fireEvent.load(photo())
    const file = new File(['x'], 'ben.gif', { type: 'image/gif' })

    await userEvent.click(screen.getByLabelText('Onay veriyorum'))
    await userEvent.upload(screen.getByLabelText('Fotoğraf dosyası'), file)
    expect(await screen.findByText(message)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Fotoğrafı kaldır' }))

    expect(await screen.findByText('Fotoğraf kaldırıldı.')).toBeInTheDocument()
    expect(api.calls.at(-1)?.path).toBe('/api/v1/me/photo/remove')
  })
})
