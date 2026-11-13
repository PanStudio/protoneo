/// <reference types="vitest/config" />
import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import { readFileSync } from 'node:fs'

// Python project metadata is the release version source for both runtimes.
const metadata = readFileSync(new URL('../pyproject.toml', import.meta.url), 'utf8')
const version = metadata.match(/^version\s*=\s*"([^"]+)"/m)?.[1]
if (!version) throw new Error('Missing project version in pyproject.toml')

function preloadPrimaryFont(): Plugin {
  return {
    name: 'protoneo-preload-font',
    transformIndexHtml: {
      order: 'post',
      handler(html, ctx) {
        if (!ctx.bundle) return html
        const font = Object.keys(ctx.bundle).find((name) =>
          name.includes('instrument-sans-latin-wdth-normal') && name.endsWith('.woff2'),
        )
        if (!font) return html
        return [
          {
            tag: 'link',
            attrs: { rel: 'preload', as: 'font', type: 'font/woff2', href: `/${font}`, crossorigin: '' },
            injectTo: 'head',
          },
        ]
      },
    },
  }
}

export default defineConfig({
  plugins: [vue(), preloadPrimaryFont()],
  define: { __APP_VERSION__: JSON.stringify(version) },
  build: {
    modulePreload: {
      polyfill: false,
      resolveDependencies: (_filename, deps) => deps.filter((d) => !/^(assets\/)?pdf[-.]/.test(d)),
    },
    rollupOptions: {
      treeshake: {
        moduleSideEffects: (id) => !/\/node_modules\/d3(-|\/)/.test(id),
      },
      output: {
        manualChunks(id) {
          if (id.includes('/node_modules/pdfjs-dist/')) return 'pdf'
          return undefined
        },
      },
    },
  },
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
