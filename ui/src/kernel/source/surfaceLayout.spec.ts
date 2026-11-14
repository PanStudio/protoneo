import { afterEach, describe, expect, it } from 'vitest'
import { createApp, defineComponent, h, ref } from 'vue'
import { useSurfacePanes } from './surfaceLayout'

afterEach(() => document.body.replaceChildren())

type Panes = ReturnType<typeof useSurfacePanes>

/** The panes of a surface measured at `width`, alone or not. */
function panes(width: number, alone: boolean): Panes {
  let out: Panes | null = null
  const Host = defineComponent({
    setup() {
      const root = ref<HTMLElement | null>(null)
      out = useSurfacePanes(root, () => alone)
      return () => h('div', { ref: root })
    },
  })
  const el = document.body.appendChild(document.createElement('div'))
  const proto = HTMLElement.prototype.getBoundingClientRect
  HTMLElement.prototype.getBoundingClientRect = () => ({ width }) as DOMRect
  try {
    createApp(Host).mount(el)
  } finally {
    HTMLElement.prototype.getBoundingClientRect = proto
  }
  return out!
}

const shown = (p: Panes) => [p.showNav.value, p.showDoc.value, p.showInspector.value]

describe('useSurfacePanes alone', () => {
  it('shows the page by itself on a wide surface', () => {
    expect(shown(panes(1440, true))).toEqual([false, true, false])
  })

  it("keeps a phone's three views, one at a time, so its room only gains the window", () => {
    const p = panes(390, true)
    expect(shown(p)).toEqual([false, true, false])
    p.showInspectorTab()
    expect(shown(p)).toEqual([false, false, true])
    p.toggleNav()
    expect(shown(p)).toEqual([true, false, false])
  })
})
