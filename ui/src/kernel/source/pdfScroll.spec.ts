import { describe, expect, it, vi } from 'vitest'
import { nextTick, ref, watch } from 'vue'
import { useZoomPlace } from './pdfScroll'
import { usePdfZoom } from './pdfZoom'

describe('useZoomPlace', () => {
  it('keeps the point under a pinch where it was once the pages double', async () => {
    const zoom = usePdfZoom()
    let rendered = false
    const el = {
      scrollTop: 1000,
      scrollLeft: 0,
      clientWidth: 900,
      get scrollHeight() { return rendered ? 20000 : 10000 },
      get scrollWidth() { return rendered ? 1800 : 900 },
      getBoundingClientRect: () => ({ left: 100, top: 50 }),
    } as unknown as HTMLElement
    const settled = vi.fn()
    const onWheel = useZoomPlace(ref(el), zoom.scale, () => zoom, settled)
    watch(zoom.scale, () => void (rendered = true), { flush: 'post' })
    for (let i = 0; i < 3; i++) onWheel({ ctrlKey: true, deltaY: -15, deltaMode: 0, clientX: 700, clientY: 450, preventDefault: () => {} } as unknown as WheelEvent)
    await nextTick()
    await nextTick()
    // The pointer sat 400px down and 600px across: 14% and two thirds of the way.
    expect([Math.round(el.scrollTop), Math.round(el.scrollLeft)]).toEqual([2400, 600])
    expect(settled).toHaveBeenCalledOnce()
  })
})
