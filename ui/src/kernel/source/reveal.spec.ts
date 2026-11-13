import { describe, expect, it, vi } from 'vitest'
import { revealInPane } from './reveal'

function box(el: HTMLElement, top: number, height: number): void {
  el.getBoundingClientRect = () => ({ top, bottom: top + height, height, left: 0, right: 100, width: 100, x: 0, y: top, toJSON: () => ({}) })
}

function pane(height: number, content: number): HTMLElement {
  const el = document.createElement('div')
  el.style.overflowY = 'auto'
  Object.defineProperty(el, 'clientHeight', { value: height })
  Object.defineProperty(el, 'scrollHeight', { value: content })
  el.scrollBy = vi.fn() as typeof el.scrollBy
  return el
}

describe('revealInPane', () => {
  it('moves only the nearest scrolling pane, never the split around it', () => {
    const outer = pane(500, 528)
    const inner = pane(400, 4000)
    const target = document.createElement('p')
    outer.append(inner)
    inner.append(target)
    box(inner, 100, 400)
    box(target, 900, 40)
    revealInPane(target, 'center')
    expect(inner.scrollBy).toHaveBeenCalledWith({ top: 620, behavior: 'auto' })
    expect(outer.scrollBy).not.toHaveBeenCalled()
  })

  it('leaves a target that is already in view where it is', () => {
    const inner = pane(400, 4000)
    const target = document.createElement('p')
    inner.append(target)
    box(inner, 100, 400)
    box(target, 200, 40)
    revealInPane(target, 'nearest')
    expect(inner.scrollBy).not.toHaveBeenCalled()
  })
})
