import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    // IPv4 explicitly: plain "localhost" binds only ::1 on some Windows
    // machines, and then http://127.0.0.1:5173/ (what NISDAS.bat opens) fails.
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    // Same-origin API in dev: /api/* and /media/* are forwarded to Django.
    // Removes CORS from the picture and works in any browser/sandbox.
    proxy: {
      '/api':   { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/media': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
})
