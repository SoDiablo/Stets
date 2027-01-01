/** The real production build: manifest, icons and a service worker that leaves /api alone. */
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build } from 'vite'
import { afterAll, beforeAll, expect, it } from 'vitest'

let dist = ''
beforeAll(async () => {
  dist = mkdtempSync(join(tmpdir(), 'stets-build-'))
  await build({ logLevel: 'error', build: { outDir: dist, emptyOutDir: true } })
}, 60_000)
afterAll(() => rmSync(dist, { recursive: true, force: true }))

const read = (name: string) => readFileSync(join(dist, name), 'utf8')

it('has a manifest with icons that exist, linked from index.html', () => {
  const manifest = JSON.parse(read('manifest.webmanifest')) as Record<string, unknown> & {
    icons: { src: string; sizes: string; purpose?: string }[]
  }
  expect(manifest).toMatchObject({
    name: 'STETS – Spor Tesisi ve Ekipman Takip Sistemi',
    short_name: 'STETS',
    start_url: '/',
    display: 'standalone',
    lang: 'tr',
  })
  expect(manifest.icons.map(({ sizes, purpose }) => [sizes, purpose])).toEqual([
    ['192x192', undefined],
    ['512x512', undefined],
    ['512x512', 'maskable'],
  ])
  for (const icon of manifest.icons) expect(existsSync(join(dist, icon.src))).toBe(true)
  expect(read('index.html')).toContain('rel="manifest"')
  expect(existsSync(join(dist, 'icons/apple-touch-icon.png'))).toBe(true)
})

it('stores the app shell only and never answers /api', () => {
  const worker = read('sw.js')
  const stored = [...worker.matchAll(/url"?:\s*"([^"]+)"/g)].map((match) => match[1])
  expect(stored).toContain('index.html')
  expect(new Set(stored).size).toBe(stored.length)
  expect(stored.some((url) => /^assets\/.+\.js$/.test(url))).toBe(true)
  expect(stored.filter((url) => url.includes('api/'))).toEqual([])
  // One rule only: page loads get index.html, except under /api. No rule stores answers.
  expect(worker.match(/registerRoute\(/g)).toHaveLength(1)
  expect(worker).toMatch(/NavigationRoute\([\s\S]+denylist:\s*\[\/\^\\\/api\(\\\/\|\$\)\/\]/)
  // A new deploy takes over by itself.
  expect(worker).toMatch(/skipWaiting\(\)/)
  expect(worker).toContain('clientsClaim()')
  expect(worker).not.toMatch(/NetworkFirst|CacheFirst|StaleWhileRevalidate/)
})
