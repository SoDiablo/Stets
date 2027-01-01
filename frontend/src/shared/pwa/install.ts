/** Can this browser install the app, and how? */
import { useSyncExternalStore } from 'react'

/** Chromium only; not in the TypeScript DOM types. */
interface InstallPromptEvent extends Event {
  prompt: () => Promise<unknown>
}

let promptEvent: InstallPromptEvent | null = null
const listeners = new Set<() => void>()

function setPrompt(event: InstallPromptEvent | null) {
  promptEvent = event
  listeners.forEach((listener) => listener())
}

// At import time: the browser fires the event once, maybe before the first component mounts.
window.addEventListener('beforeinstallprompt', (event) => {
  // Our own button asks instead of the browser's banner.
  event.preventDefault()
  setPrompt(event as InstallPromptEvent)
})
window.addEventListener('appinstalled', () => setPrompt(null))

const isInstalled = () =>
  window.matchMedia('(display-mode: standalone)').matches ||
  (navigator as { standalone?: boolean }).standalone === true

/** iOS has no install prompt. An iPad says it is a Mac, but a Mac has no touch screen. */
const isIos = () =>
  /iPhone|iPad|iPod/.test(navigator.userAgent) ||
  (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1)

export type InstallOption = 'prompt' | 'ios' | null

function option(): InstallOption {
  if (isInstalled()) return null
  if (promptEvent) return 'prompt'
  return isIos() ? 'ios' : null
}

/** 'prompt' = the button works, 'ios' = show the hint, null = installed or not supported. */
export function useInstallOption(): InstallOption {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, option)
}

export async function installApp(): Promise<void> {
  const event = promptEvent
  // An event can ask only once; the browser sends a new one if the user says no.
  setPrompt(null)
  await event?.prompt()
}
