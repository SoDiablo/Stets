/**
 * Whether this browser had a session (set at login, cleared at logout and on any 401).
 *
 * The session cookie is httpOnly, so the app cannot see it. Without this hint every first visit
 * would ask GET /auth/me and get a 401 that browsers log as a console error. The hint holds no
 * secret: if it is wrong, the API still decides (one 401, then the hint is cleared).
 */
const KEY = 'stets.v1.hadSession'

export function hadSession(): boolean {
  try {
    return window.localStorage.getItem(KEY) === '1'
  } catch {
    return true // storage disabled: ask the server
  }
}

export function rememberSession(active: boolean): void {
  try {
    if (active) window.localStorage.setItem(KEY, '1')
    else window.localStorage.removeItem(KEY)
  } catch {
    // Storage disabled: nothing to remember.
  }
}
