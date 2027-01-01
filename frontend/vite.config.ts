/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    // Installable app. The service worker holds the built app shell only. There is no rule for
    // /api, so the service worker never answers or stores an API request.
    VitePWA({
      registerType: 'autoUpdate',
      // src/shared/pwa/service-worker.ts registers it and decides when to reload.
      injectRegister: false,
      // globPatterns below already takes them.
      includeManifestIcons: false,
      manifest: {
        id: '/',
        name: 'STETS – Spor Tesisi ve Ekipman Takip Sistemi',
        short_name: 'STETS',
        description: 'Spor tesisi, ekipman, zimmet, bakım ve arıza takibi.',
        lang: 'tr',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        theme_color: '#13254a', // --c-navy-900
        background_color: '#f3f5f9', // --c-canvas
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png' },
          {
            src: '/icons/icon-maskable-512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'maskable',
          },
        ],
        // A role that may not open the page sees the usual "no access" page.
        shortcuts: [
          { name: 'QR Oluştur', url: '/qr-olustur' },
          { name: 'Kapı Okuyucu', url: '/kapilar' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,woff2,svg,png}'],
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api(\/|$)/],
        cleanupOutdatedCaches: true,
        skipWaiting: true,
        clientsClaim: true,
      },
    }),
  ],
  build: {
    rolldownOptions: {
      output: {
        // Library code in its own chunks: the app chunk stays small, and the libraries stay
        // cached in the browser when only our code changes. No behaviour change.
        codeSplitting: {
          groups: [
            {
              name: 'react',
              test: /node_modules[\\/](react|react-dom|react-router|scheduler)[\\/]/,
              priority: 2,
            },
            // Only the two camera pages need the QR decoder (P3-K4).
            { name: 'jsqr', test: /node_modules[\\/]jsqr[\\/]/, priority: 3 },
            { name: 'vendor', test: /node_modules[\\/]/, priority: 1 },
          ],
        },
      },
    },
  },
  server: {
    port: 5173,
    // The backend runs on :8000 in development; same-origin requests keep the session cookie simple.
    // 127.0.0.1 (not "localhost"): Node may resolve localhost to ::1 while uvicorn binds IPv4.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: true,
  },
})
