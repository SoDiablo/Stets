/**
 * Registers the service worker (built by vite-plugin-pwa) and picks up a new deploy by itself.
 *
 * The new worker takes over at once, but the open page still runs the old code. Reloading right
 * away could lose a half-filled form, so the page reloads when the user goes to another page.
 */
import type { createBrowserRouter } from 'react-router'

/** A page that stays open all day (Kapı Okuyucu) still asks for a new version. */
const UPDATE_CHECK_MS = 60 * 60 * 1000

type Router = Pick<ReturnType<typeof createBrowserRouter>, 'state' | 'subscribe'>

export function registerServiceWorker(router: Router): void {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return
  const { serviceWorker } = navigator
  // The very first worker also "takes over"; that is not an update.
  if (serviceWorker.controller) {
    serviceWorker.addEventListener(
      'controllerchange',
      () => reloadOnNextPage(router, (url) => window.location.assign(url)),
      { once: true },
    )
  }
  serviceWorker
    .register('/sw.js')
    .then((registration) => {
      window.setInterval(() => void registration.update().catch(() => undefined), UPDATE_CHECK_MS)
    })
    // Without it the app works as before, it just cannot be installed.
    .catch((error: unknown) => console.warn('Service worker kaydedilemedi.', error))
}

/** Loads the next page from the server instead of inside the old app. */
export function reloadOnNextPage(router: Router, load: (url: string) => void): void {
  const from = router.state.location.pathname
  let done = false
  router.subscribe(({ location, navigation }) => {
    const target = navigation.location ?? location
    if (done || target.pathname === from) return
    done = true
    load(target.pathname + target.search + target.hash)
  })
}
