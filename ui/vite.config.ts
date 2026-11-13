/// <reference types="vitest/config" />
import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import { readFileSync } from 'node:fs'

// Python project metadata is the release version source for both runtimes.
const metadata = readFileSync(new URL('../pyproject.toml', import.meta.url), 'utf8')
const version = metadata.match(/^version\s*=\s*"([^"]+)"/m)?.[1]
if (!version) throw new Error('Missing project version in pyproject.toml')

// The faces every first paint sets: the interface grotesk, and the serif of each
// page's title and of paper titles. Without a preload the serif is found only
// after data renders, and its swap reflows the page.
const FIRST_PAINT_FONTS = [
  'schibsted-grotesk-latin-wght-normal',
  'literata-latin-opsz-normal',
]

function preloadFirstPaintFonts(): Plugin {
  return {
    name: 'protoneo-preload-fonts',
    transformIndexHtml: {
      order: 'post',
      handler(html, ctx) {
        if (!ctx.bundle) return html
        const names = Object.keys(ctx.bundle)
        return FIRST_PAINT_FONTS.flatMap((face) => {
          const font = names.find((name) => name.includes(`${face}-`) && name.endsWith('.woff2'))
          return font
            ? [{ tag: 'link', attrs: { rel: 'preload', as: 'font', type: 'font/woff2', href: `/${font}`, crossorigin: '' }, injectTo: 'head' as const }]
            : []
        })
      },
    },
  }
}

export default defineConfig({
  plugins: [vue(), preloadFirstPaintFonts()],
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
        // Folds the many tiny shared chunks (a primitive, a store) into their
        // neighbours: over HTTP/1.1 thirty small requests queue behind six
        // connections and cost more than the bytes they save.
        experimentalMinChunkSize: 8_000,
        manualChunks(id) {
          if (id.includes('/node_modules/pdfjs-dist/')) return 'pdf'
          // The stance chart's scales ride beside the run console, preloaded
          // with it, so the console stays under the 28 KB chunk budget.
          if (/\/node_modules\/d3-/.test(id)) return 'd3'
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
