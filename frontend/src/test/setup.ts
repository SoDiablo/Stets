import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

afterEach(() => {
  cleanup()
  // Undo mockApi() (and any other vi.stubGlobal) so tests never share a fake fetch.
  vi.unstubAllGlobals()
})
