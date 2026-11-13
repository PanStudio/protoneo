import { describe, expect, it, vi } from 'vitest'
import { usePdfZoom } from './pdfZoom'

const wheel = (deltaY: number, ctrlKey = true) => ({ deltaY, ctrlKey, deltaMode: 0, preventDefault: vi.fn() }) as unknown as WheelEvent

describe('usePdfZoom', () => {
  it('steps a quarter on the keys and fits again on 0', () => {
    const zoom = usePdfZoom()
    expect(zoom.known.value).toBe(false)
    zoom.measure(720, 600)
    expect(zoom.known.value).toBe(true)
    expect(zoom.scale.value).toBeCloseTo(1.2)
    zoom.key('zoom-in')
    expect([zoom.scale.value, zoom.fitted.value]).toEqual([1.25, false])
    zoom.key('zoom-out')
    zoom.key('zoom-out')
    expect(zoom.scale.value).toBe(0.75)
    zoom.key('fit')
    expect([zoom.scale.value, zoom.fitted.value]).toEqual([1.2, true])
  })

  it('zooms the paper on a pinch once its travel adds up, and leaves a plain wheel to scroll', () => {
    const zoom = usePdfZoom()
    zoom.measure(600, 600)
    const plain = wheel(-200, false)
    zoom.wheel(plain)
    expect(zoom.scale.value).toBe(1)
    expect(plain.preventDefault).not.toHaveBeenCalled()
    const slow = [wheel(-15), wheel(-15)]
    for (const event of slow) zoom.wheel(event)
    expect(zoom.scale.value).toBe(1)
    expect(slow[0]!.preventDefault).toHaveBeenCalled()
    zoom.wheel(wheel(-15))
    expect(zoom.scale.value).toBeCloseTo(1.1)
    zoom.wheel(wheel(100))
    expect(zoom.scale.value).toBeCloseTo(1)
  })
})

describe('a kept zoom', () => {
  it('reopens a source at the zoom set by hand, and Fit forgets it', () => {
    localStorage.clear()
    const first = usePdfZoom(() => 'src_a')
    first.measure(600, 600)
    first.key('zoom-in')
    const again = usePdfZoom(() => 'src_a')
    expect([again.scale.value, again.known.value]).toEqual([1.25, true])
    again.measure(600, 600)
    expect([again.scale.value, again.fitted.value]).toEqual([1.25, false])
    expect(usePdfZoom(() => 'src_b').fitted.value).toBe(true)
    again.key('fit')
    expect(usePdfZoom(() => 'src_a').fitted.value).toBe(true)
  })
})
