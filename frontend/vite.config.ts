/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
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
