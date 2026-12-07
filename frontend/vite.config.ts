/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // In development the page comes from Vite (port 5173) and the API from the
    // gateway (port 80). Vite forwards /api, so for the browser both are the same
    // site: no CORS, and the session cookie works (docs/06 D1.2).
    proxy: { '/api': 'http://localhost' },
  },
  test: { environment: 'jsdom' },
})
