import { beforeAll, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, ref } from 'vue'
import PCombobox from './PCombobox.vue'
import PIcon from './PIcon.vue'
import PTabs from './PTabs.vue'
import PVirtualList from './PVirtualList.vue'

beforeAll(() => {
  Element.prototype.scrollIntoView ??= () => undefined
})

describe('modernized kernel UI primitives', () => {
  it('renders Lucide SVG icons through PIcon with stable name prop', () => {
    const host = document.createElement('div')
    const app = createApp({ render: () => h(PIcon, { name: 'document', size: 18 }) })
    app.mount(host)
    const svg = host.querySelector('svg.pn-icon')
    expect(svg).not.toBeNull()
    expect(svg?.getAttribute('aria-hidden')).toBe('true')
    app.unmount()
  })

  it('switches tabs through reka-ui PTabs and updates v-model', async () => {
    const host = document.createElement('div')
    const current = ref('a')
    const app = createApp({
      render: () =>
        h(PTabs, {
          modelValue: current.value,
          'onUpdate:modelValue': (v: string) => (current.value = v),
          label: 'Test views',
          tabs: [
            { id: 'a', label: 'Alpha', count: 2 },
            { id: 'b', label: 'Beta' },
          ],
        }),
    })
    app.mount(host)
    const buttons = host.querySelectorAll('[role="tab"]')
    expect(buttons).toHaveLength(2)
    expect(buttons[0]?.getAttribute('aria-selected')).toBe('true')
    ;(buttons[1] as HTMLElement).click()
    await nextTick()
    expect(current.value).toBe('b')
    app.unmount()
  })

  it('filters options in PCombobox and renders PVirtualList', async () => {
    const host = document.createElement('div')
    document.body.appendChild(host)
    const query = ref('sec')
    const app = createApp({
      render: () =>
        h('div', [
          h(PCombobox, {
            inline: true,
            query: query.value,
            'onUpdate:query': (v: string) => (query.value = v),
            items: [
              { id: '1', label: 'First item', group: 'Places' },
              { id: '2', label: 'Second item', group: 'Places', shortcut: 'G S' },
            ],
          }),
          h(
            PVirtualList,
            { items: ['one', 'two', 'three'], virtualizeAbove: 10 },
            { default: ({ item }: { item: unknown }) => h('span', { class: 'v-item' }, String(item)) },
          ),
        ]),
    })
    app.mount(host)
    await nextTick()
    expect(host.textContent).toContain('Second item')
    expect(host.textContent).not.toContain('First item')
    expect(host.querySelectorAll('.v-item')).toHaveLength(3)
    app.unmount()
    host.remove()
  })
})
