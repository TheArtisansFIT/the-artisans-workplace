import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The production API base URL is injected at build time so the frontend can be
// deployed on a different origin than the backend without editing source.
// Set VITE_API_BASE_URL when building for production (for example
// https://api.example.com). In development the Vite server proxies /api to the
// local backend, so the fallback "/api" (same-origin) is used.
const API_BASE_URL_JSON = JSON.stringify(
  process.env.VITE_API_BASE_URL || '/api',
)

export default defineConfig({
  plugins: [react()],

  define: {
    // Injected as a literal string, so no import.meta is needed in source.
    __API_BASE_URL__: API_BASE_URL_JSON,
  },

  server: {
    port: 5173,

    proxy: {
      '/api': {
        target: 'http://localhost:5000',
        changeOrigin: true,
      },

      '/health': {
        target: 'http://localhost:5000',
        changeOrigin: true,
      },
    },
  },
})
