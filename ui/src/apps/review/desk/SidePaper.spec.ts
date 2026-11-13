import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref } from 'vue'
import type { ApiClient } from '../../../kernel/api/client'
import { kernelServicesKey } from '../../../kernel/services'
import SidePaper from './SidePaper.vue'

const { reveal } = vi.hoisted(() => ({ reveal: vi.fn(async (_id: string) => {}) }))
vi.mock('../../../kernel/source/SourceViewer.vue', async () => {
  const { defineComponent, h } = await import('vue')
  return {
    default: defineComponent({ props: ['sourceId'], setup: (props, { expose }) => (expose({ reveal }), () => h('div', { class: 'viewer', 'data-source': props.sourceId })) }),
  }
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

function mount(sourceIds: string[], focus: { value: string | null }) {
  const api = { get: vi.fn(async () => ({ items: [], next_cursor: null })) } as unknown as ApiClient
  const side = ref<{ cite: (id: string) => Promise<void> } | null>(null)
  const Host = defineComponent({
    render: () => h(SidePaper, { ref: side, sourceIds, open: false, focus: focus.value, 'onUpdate:focus': (v: string | null) => (focus.value = v) }),
  })
  const app = createApp(Host)
  app.provide(kernelServicesKey, { api, apps: [] })
  app.use(createPinia())
  const root = document.body.appendChild(document.createElement('div'))
  app.mount(root)
  return { app, root, side }
}

describe('SidePaper', () => {
  it('names the paper and its supplement, and opens a citation in the file it quotes', async () => {
    const focus = ref<string | null>(null)
    const { app, root, side } = mount(['src', 'sup'], focus)
    await flush()
    const labels = [...root.querySelectorAll('[role="tab"]')].map((b) => b.textContent?.trim())
    expect(labels.slice(0, 2)).toEqual(['Paper', 'Supplement'])
    expect(root.querySelector<HTMLElement>('.viewer')!.dataset.source).toBe('src')

    await side.value!.cite('sup:00002')
    await flush()
    expect(focus.value).toBe('sup:00002')
    expect(root.querySelector<HTMLElement>('.viewer')!.dataset.source).toBe('sup')
    app.unmount()
  })

  it('brings the paper back and finds the span again when the same citation is clicked from your notes', async () => {
    const focus = ref<string | null>('src:00003')
    const { app, root, side } = mount(['src'], focus)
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
