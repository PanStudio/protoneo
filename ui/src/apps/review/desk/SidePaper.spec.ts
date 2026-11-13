import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref } from 'vue'
import type { ApiClient } from '../../../kernel/api/client'
import { kernelServicesKey } from '../../../kernel/services'
import SidePaper from './SidePaper.vue'

const { reveal } = vi.hoisted(() => ({ reveal: vi.fn(async (_id: string) => {}) }))
vi.mock('../../../kernel/source/SourceViewer.vue', async () => {
  const { defineComponent, h } = await import('vue')
  return { default: defineComponent({ setup: (_, { expose }) => (expose({ reveal }), () => h('div', { class: 'viewer' })) }) }
})
vi.mock('../../../kernel/reading/NotesPanel.vue', async () => {
  const { defineComponent, h } = await import('vue')
  return { __esModule: true, default: defineComponent({ setup: () => () => h('div', { class: 'notes' }) }) }
})

const flush = async () => {
  for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r))
  await nextTick()
}

afterEach(() => document.body.replaceChildren())

describe('SidePaper', () => {
  it('brings the paper back and finds the span again when the same citation is clicked from your notes', async () => {
    const api = { get: vi.fn(async () => ({ items: [], next_cursor: null })) } as unknown as ApiClient
    const focus = ref<string | null>('src:00003')
    const side = ref<{ cite: (id: string) => Promise<void> } | null>(null)
    const Host = defineComponent({
      render: () => h(SidePaper, { ref: side, sourceId: 'src', open: false, focus: focus.value, 'onUpdate:focus': (v: string | null) => (focus.value = v) }),
    })
    const app = createApp(Host)
    app.provide(kernelServicesKey, { api, apps: [] })
    app.use(createPinia())
    const root = document.body.appendChild(document.createElement('div'))
    app.mount(root)
    await flush()

    const tab = [...root.querySelectorAll('button')].find((b) => /notes/i.test(b.textContent ?? ''))!
    tab.click()
    await flush()
    expect(root.querySelector<HTMLElement>('.viewer')!.style.display).toBe('none')

    await side.value!.cite('src:00003')
    await flush()
    expect(root.querySelector<HTMLElement>('.viewer')!.style.display).toBe('')
    expect(reveal).toHaveBeenCalledWith('src:00003')
    app.unmount()
  })
})
