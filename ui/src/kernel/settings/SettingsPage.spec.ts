import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import SettingsPage from './SettingsPage.vue'

vi.mock('../stores/settings', () => ({
  useSettingsStore: () => ({ status: 'idle', error: null, lineups: [], endpoints: () => ({ localhost: [], lan: [] }), pdfOptions: () => ({ do_ocr: false }), load: vi.fn() }),
}))
vi.mock('../stores/system', () => ({
  useSystemStore: () => ({ status: 'idle', error: null, health: null, checkedAt: null, subscriptions: [], lineup: null, load: vi.fn() }),
}))
vi.mock('../stores/theme', () => ({ useThemeStore: () => ({ choice: 'system', density: 'roomy', size: 'default' }) }))

let app: App | null = null
const scroll = Element.prototype.scrollIntoView
afterEach(() => {
  app?.unmount()
  Element.prototype.scrollIntoView = scroll
})

const frame = () => new Promise<void>((resolve) => requestAnimationFrame(() => resolve()))

describe('SettingsPage', () => {
  it('brings the current section into view with the next frame, not mid-mount', async () => {
    const into = vi.fn()
    Element.prototype.scrollIntoView = into
    const blank = { render: () => null }
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/settings/:section?', name: 'settings', component: blank }] })
    await router.push('/settings/endpoints')
    app = createApp({ render: () => h(SettingsPage) }).use(router)
    const host = document.createElement('div')
    app.mount(host)
    for (let i = 0; i < 10; i++) await nextTick()
    // Mid-mount it would lay the page out before the settings are sent for.
    expect(into).not.toHaveBeenCalled()
    await frame()
    expect(into).toHaveBeenCalledOnce()
    expect((into.mock.contexts[0] as HTMLElement).textContent).toContain('Endpoints')
  })
})
