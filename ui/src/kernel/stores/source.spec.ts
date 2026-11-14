import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import type { ApiClient } from '../api/client'
import { kernelServicesKey } from '../services'
import { warmPdf } from '../source/pdf'
import { useSourceStore } from './source'

vi.mock('../source/pdf', () => ({ warmPdf: vi.fn() }))

function setup() {
  const api = {
    get: vi.fn(() => new Promise(() => undefined)),
    url: (path: string, opts: { path: { id: string } }) => path.replace('{id}', opts.path.id),
  } as unknown as ApiClient
  const app = createApp(defineComponent({ render: () => null }))
  app.use(createPinia())
  app.provide(kernelServicesKey, { api, apps: [] })
  return app.runWithContext(() => useSourceStore('src_a'))
}

beforeEach(() => vi.mocked(warmPdf).mockClear())

describe('warmFile', () => {
  it('starts the bytes before anything asked for the row, and leaves them to the row after', () => {
    const store = setup()
    store.warmFile()
    expect(warmPdf).toHaveBeenCalledExactlyOnceWith('/api/v1/sources/src_a/file')

    void store.load()
    store.warmFile()
    expect(warmPdf).toHaveBeenCalledOnce()
  })
})
