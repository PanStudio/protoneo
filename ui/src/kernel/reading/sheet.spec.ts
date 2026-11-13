import { beforeEach, describe, expect, it } from 'vitest'
import { nextTick, ref } from 'vue'
import type { SurfaceLayout } from '../source/surfaceLayout'
import { useSheet } from './sheet'

describe('useSheet', () => {
  beforeEach(() => localStorage.clear())

  it('folds on a tablet until the reader asks for a view, and only there', async () => {
    const layout = ref<SurfaceLayout>('stacked')
    const tab = ref('passage')
    const sheet = useSheet(layout, tab, () => false)
    expect(sheet.peek.value).toBe(true)
    tab.value = 'ask'
    await nextTick()
    expect(sheet.peek.value).toBe(false)
    expect(sheet.fold()).toBe(true)
    expect(sheet.peek.value).toBe(true)
    layout.value = 'wide'
    expect(sheet.peek.value).toBe(false)
    expect(sheet.fold()).toBe(false)
  })

  it('opens for a link that asks, and as the reader last left it', () => {
    const layout = ref<SurfaceLayout>('stacked')
    expect(useSheet(layout, ref('passage'), () => true).peek.value).toBe(false)
    useSheet(layout, ref('passage'), () => false).toggle()
    expect(useSheet(layout, ref('passage'), () => false).peek.value).toBe(false)
  })
})
