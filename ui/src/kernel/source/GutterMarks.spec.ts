import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick } from 'vue'
import GutterMarks from './GutterMarks.vue'
import type { SpanMark } from './layers'
import type { GutterRow } from './placement'

const mark = (id: string): SpanMark => ({ id, spanId: 's', layer: 'l', shape: 'claim', color: 'var(--pn-accent)', label: `mark ${id}` })
const row: GutterRow = { spanId: 's', side: 'left', top: 0, visible: [mark('a')], overflow: [mark('b'), mark('c')] }

afterEach(() => document.body.replaceChildren())

function mount() {
  const root = document.body.appendChild(document.createElement('div'))
  const app = createApp({ render: () => h(GutterMarks, { rows: [row], side: 'left' }) })
  app.mount(root)
  const more = root.querySelector<HTMLButtonElement>('.more')!
  return { app, root, more }
}

describe('GutterMarks', () => {
  it('opens the rest of a crowded row, and Esc closes it back onto its +n', async () => {
    const { app, root, more } = mount()
    more.click()
    await nextTick()
    expect(more.getAttribute('aria-expanded')).toBe('true')
    expect([...root.querySelectorAll('.list .item')].map((b) => b.textContent?.trim())).toEqual(['mark b', 'mark c'])
    root.querySelector<HTMLButtonElement>('.list .item')!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    expect(root.querySelector('.list')).toBeNull()
    expect(document.activeElement).toBe(more)
    app.unmount()
  })

  it('closes on a press outside the list, and stays open for a press inside it', async () => {
    const { app, root, more } = mount()
    more.click()
    await nextTick()
    root.querySelector('.list')!.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
    await nextTick()
    expect(root.querySelector('.list')).not.toBeNull()
    document.body.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
    await nextTick()
    expect(root.querySelector('.list')).toBeNull()
    expect(more.getAttribute('aria-expanded')).toBe('false')
    app.unmount()
  })
})
