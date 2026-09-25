/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { readFileSync } from 'node:fs'

const { version } = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')) as {
  version: string
}

export default defineConfig({
  plugins: [vue()],
  define: { __APP_VERSION__: JSON.stringify(version) },
  server: {
    port: 3000,
    proxy: {
      // The Host header stays as the dev server's so the API sees a same-origin
      // request (Origin matches Host) for both HTTP and the events WebSocket.
      // Cookies pass through unchanged in both directions.
      '/api': {
        target: process.env.PROTONEO_API ?? 'http://127.0.0.1:5002',
        changeOrigin: false,
        ws: true,
        secure: false,
      },
    },
  },
  test: {
    environment: 'jsdom',
    include: ['src/kernel/**/*.spec.ts', 'src/apps/**/*.spec.ts'],
  },
})
