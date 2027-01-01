import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { InstallApp } from './InstallApp'
import { OfflineBanner } from './OfflineBanner'
import { reloadOnNextPage } from './service-worker'

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1'

function offerInstall() {
  const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), {
    prompt: vi.fn().mockResolvedValue(undefined),
  })
  act(() => void window.dispatchEvent(event))
  return event
}

afterEach(() => {
  act(() => void window.dispatchEvent(new Event('appinstalled')))
  vi.restoreAllMocks()
})

describe('Uygulamayı yükle', () => {
  it('shows nothing where the browser cannot install', () => {
    const { container } = render(<InstallApp />)
    expect(container).toBeEmptyDOMElement()
  })

  it('asks the browser once and then goes away', async () => {
    render(<InstallApp />)
    const event = offerInstall()
    expect(event.defaultPrevented).toBe(true)

    await userEvent.click(screen.getByRole('button', { name: 'Uygulamayı yükle' }))

    expect(event.prompt).toHaveBeenCalledOnce()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('is hidden in the installed app', () => {
    vi.spyOn(window, 'matchMedia').mockImplementation(
      (query) => ({ matches: query === '(display-mode: standalone)' }) as MediaQueryList,
    )
    render(<InstallApp />)
    offerInstall()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('explains the steps on iOS, which has no prompt', () => {
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(IPHONE)
    render(<InstallApp />)
    expect(screen.getByText(/Paylaş → Ana Ekrana Ekle/)).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('stays closed on the login page, but not in Ayarlar', async () => {
    const login = render(<InstallApp dismissible />)
    offerInstall()
    await userEvent.click(screen.getByRole('button', { name: 'Kapat' }))
    login.unmount()

    const again = render(<InstallApp dismissible />)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    again.unmount()
    render(<InstallApp />)
    expect(screen.getByRole('button', { name: 'Uygulamayı yükle' })).toBeInTheDocument()
  })
})

describe('offline message', () => {
  const MESSAGE = 'İnternet bağlantısı yok. Bağlantı gelince sayfa yenilenecek.'
  const show = (form: boolean) => {
    const reload = vi.fn()
    render(
      <QueryClientProvider client={new QueryClient()}>
        <OfflineBanner reload={reload} />
        {form ? <input autoFocus /> : null}
      </QueryClientProvider>,
    )
    expect(screen.queryByText(MESSAGE)).not.toBeInTheDocument()
    act(() => void window.dispatchEvent(new Event('offline')))
    expect(screen.getByText(MESSAGE)).toBeInTheDocument()
    act(() => void window.dispatchEvent(new Event('online')))
    expect(screen.queryByText(MESSAGE)).not.toBeInTheDocument()
    return reload
  }

  it('loads the page again when the connection is back', () => {
    expect(show(false)).toHaveBeenCalledOnce()
  })

  it('does not throw away a form somebody is filling in', () => {
    expect(show(true)).not.toHaveBeenCalled()
  })
})

it('loads a new version when the user opens another page, not before', async () => {
  const router = createMemoryRouter([{ path: '*', element: null }], { initialEntries: ['/zimmet'] })
  const load = vi.fn()
  reloadOnNextPage(router, load)

  await router.navigate('/zimmet?sayfa=2')
  expect(load).not.toHaveBeenCalled()
  await router.navigate('/stok?q=top')
  await router.navigate('/sahalar')

  expect(load.mock.calls).toEqual([['/stok?q=top']])
})
