import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Same origin for the browser, so the session cookie works without CORS
    proxy: { '/api': process.env.API_URL || 'http://127.0.0.1:8000' },
  },
  build: { chunkSizeWarningLimit: 900 },
})
