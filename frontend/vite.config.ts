/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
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
