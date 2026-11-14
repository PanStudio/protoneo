import { beforeAll, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, ref } from 'vue'
import PCombobox from './PCombobox.vue'
import PExchange from './PExchange.vue'
import PHolders from './PHolders.vue'
import PIcon from './PIcon.vue'
import PMenu from './PMenu.vue'
import { stripCells } from './PPageStrip.vue'
import PRoute from './PRoute.vue'
import PSteer from './PSteer.vue'
import PTabs from './PTabs.vue'
import PVirtualList from './PVirtualList.vue'
import PWorking from './PWorking.vue'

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
    // Each word matches on its own, in any order, across label and group.
    query.value = 'places  FIRST'
    await nextTick()
    expect(host.textContent).toContain('First item')
    expect(host.textContent).not.toContain('Second item')
    app.unmount()
    host.remove()
  })

  it('holds Send past a soft limit and stops a busy answer on Escape', async () => {
    const host = document.createElement('div')
    const busy = ref(false)
    let stops = 0
    const app = createApp({
      render: () => h(PSteer, { modelValue: 'x'.repeat(105), label: 'Ask', limit: 100, busy: busy.value, onStop: () => stops++ }),
    })
    app.mount(host)
    const field = host.querySelector('textarea')!
    expect(field.getAttribute('aria-invalid')).toBe('true')
    expect(host.textContent).toContain('5 over the limit')
    expect(host.querySelector('button')!.disabled).toBe(true)
    field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    expect(stops).toBe(0)
    busy.value = true
    await nextTick()
    field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    expect(stops).toBe(1)
    app.unmount()
  })

  it('says how far a partly walked route leg is instead of calling it at work', () => {
    const host = document.createElement('div')
    const stages = [
      { id: 'review', label: 'Your review', owner: 'human' as const, state: 'done' as const },
      { id: 'export', label: 'Export', owner: 'human' as const, state: 'queued' as const },
    ]
    const app = createApp({ render: () => h(PRoute, { legs: [{ id: 'doc', label: 'Report', stages }] }) })
    app.mount(host)
    expect(host.querySelector('.state')?.textContent).toBe('1 of 2 done')
    expect(host.querySelector('.leg')?.classList.contains('is-queued')).toBe(true)
    app.unmount()
  })

  it('fades a folded exchange only when its words overflow', async () => {
    const tall = vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get')
    const mount = (height: number) => {
      tall.mockReturnValue(height)
      const host = document.createElement('div')
      const app = createApp({ render: () => h(PExchange, { kind: 'Answer', lines: 4 }, { default: () => 'Short.' }) })
      app.mount(host)
      return { host, app }
    }
    const short = mount(0)
    await nextTick()
    expect(short.host.querySelector('.body')!.classList.contains('cut')).toBe(false)
    expect(short.host.querySelector('.more')).toBeNull()
    short.app.unmount()
    const long = mount(400)
    await nextTick()
    expect(long.host.querySelector('.body')!.classList.contains('cut')).toBe(true)
    long.app.unmount()
    tall.mockRestore()
  })

  it('folds a long source into strip cells, lit when any of their pages was read', () => {
    expect(stripCells(3, new Set([2]))).toEqual([false, true, false])
    const long = stripCells(100, new Set([5]), 32)
    expect(long.length).toBe(25)
    expect(long.filter(Boolean)).toHaveLength(1)
    expect(long[1]).toBe(true)
    expect(stripCells(0, new Set())).toEqual([])
  })

  it('draws who holds the work, saying only the holders that hold some', () => {
    const host = document.createElement('div')
    const groups = [
      { id: 'y', label: 'with you', n: 2, tone: 'yours' as const },
      { id: 'w', label: 'with the panel', n: 0, tone: 'work' as const },
      { id: 'd', label: 'done', n: 5, tone: 'done' as const },
    ]
    const app = createApp({ render: () => h(PHolders, { groups }) })
    app.mount(host)
    expect(host.querySelector('.hold')?.getAttribute('aria-label')).toBe('2 with you, 5 done')
    expect(host.querySelectorAll('.seg')).toHaveLength(2)
    expect(host.querySelectorAll('.legend li.none')).toHaveLength(1)
    app.unmount()
  })

  it('keeps a working clock out of the live region so it is not read out every second', () => {
    const host = document.createElement('div')
    const since = new Date(Date.now() - 90_000).toISOString()
    const app = createApp({ render: () => h(PWorking, { label: 'Three seats are reading', phase: 'Checking quotes', since }) })
    app.mount(host)
    const live = host.querySelector('[role="status"]')
    expect(live?.textContent).toContain('Three seats are reading')
    expect(live?.textContent).toContain('Checking quotes')
    expect(live?.querySelector('.time')).toBeNull()
    expect(host.querySelector('.time')?.getAttribute('aria-hidden')).toBe('true')
    app.unmount()
  })

  it('makes the links and buttons put in PMenu its menu items; a checkbox item keeps it open', async () => {
    const host = document.createElement('div')
    document.body.append(host)
    const toggled = vi.fn()
    const app = createApp({
      render: () =>
        h(PMenu, { label: 'Download' }, () => [
          h('a', { href: '/a.md', download: '' }, 'Markdown'),
          ...['x', 'y'].map((k) => h('button', { key: k, type: 'button', role: 'menuitemcheckbox', 'aria-checked': 'false', onClick: toggled }, k)),
        ]),
    })
    app.mount(host)
    host.querySelector('button')!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    await nextTick()
    await nextTick()
    const menu = document.querySelector('[role="menu"]')
    expect(menu).not.toBeNull()
    expect([...menu!.children].map((c) => c.getAttribute('role'))).toEqual(['menuitem', 'menuitemcheckbox', 'menuitemcheckbox'])
    ;(menu!.children[1] as HTMLElement).click()
    await nextTick()
    await nextTick()
    expect(toggled).toHaveBeenCalledOnce()
    expect(document.querySelector('[role="menu"]')).not.toBeNull()
    app.unmount()
    host.remove()
  })

  it('takes the top match as the query narrows PCombobox, and none when nothing is left', async () => {
    const host = document.createElement('div')
    document.body.appendChild(host)
    const query = ref('')
    const picked = vi.fn()
    const app = createApp({
      render: () =>
        h(PCombobox, {
          inline: true,
          query: query.value,
          'onUpdate:query': (v: string) => (query.value = v),
          onSelect: picked,
          items: [
            { id: 'h', label: 'Home' },
            { id: 's', label: 'Settings' },
          ],
        }),
    })
    app.mount(host)
    const input = host.querySelector('input')!
    const settle = async () => {
      for (let i = 0; i < 4; i++) await nextTick()
    }
    const inHand = () => document.getElementById(input.getAttribute('aria-activedescendant') ?? '')?.textContent
    query.value = 'set'
    await settle()
    expect(inHand()).toContain('Settings')
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    expect(picked).toHaveBeenCalledWith(expect.objectContaining({ id: 's' }))
    query.value = 'zzz'
    await settle()
    expect(input.hasAttribute('aria-activedescendant')).toBe(false)
    app.unmount()
    host.remove()
  })
})
