import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, ref } from 'vue'
import RoomTabs, { type RoomGroup } from './RoomTabs.vue'

const groups: RoomGroup[] = [
  { id: 'source', label: 'Paper', sign: 'paper', tabs: [{ id: 'brief', label: 'Brief' }, { id: 'passage', label: 'Passage' }] },
  { id: 'app', label: 'Panel', sign: 'pencil', tabs: [{ id: 'cruxes', label: 'Cruxes', count: 4 }, { id: 'seats', label: 'Seats' }] },
  { id: 'yours', label: 'Yours', sign: 'ink', tabs: [{ id: 'notes', label: 'Notes', count: 27 }] },
]

let resized: (() => void) | null = null
let overflow = 0

afterEach(() => {
  document.body.replaceChildren()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const frame = () => new Promise((done) => requestAnimationFrame(done))

async function mount(shown = ref(groups)) {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(cb: () => void) {
        resized = cb
      }
      observe() {}
      disconnect() {}
    },
  )
  // jsdom lays nothing out: the row is 400 wide and its words overflow it by as much as told.
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 400)
  const measured = vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockImplementation(() => 400 + overflow)
  const host = document.createElement('div')
  document.body.append(host)
  createApp({ render: () => h(RoomTabs, { groups: shown.value, modelValue: 'brief' }) }).mount(host)
  await nextTick()
  await frame()
  return { head: host.querySelector<HTMLElement>('.room-head')!, measured }
}

describe('RoomTabs', () => {
  it('folds the groups you are not in only while the row overflows, and unfolds when it fits again', async () => {
    overflow = 30
    const { head } = await mount()
    expect(head.hasAttribute('data-tight')).toBe(true)
    // The folded names are still there to be read out.
    expect(head.querySelector('[data-group="yours"] .word')?.textContent).toBe('Notes')

    overflow = 0
    resized?.()
    expect(head.hasAttribute('data-tight')).toBe(false)
  })

  it('measures once a frame, however many renders land in it', async () => {
    overflow = 0
    const shown = ref(groups)
    const { measured } = await mount(shown)
    const before = measured.mock.calls.length
    for (const notes of [28, 29, 30]) {
      shown.value = groups.map((g) => (g.id === 'yours' ? { ...g, tabs: [{ id: 'notes', label: 'Notes', count: notes }] } : g))
      await nextTick()
    }
    expect(measured.mock.calls.length).toBe(before)
    await frame()
    expect(measured.mock.calls.length).toBe(before + 1)
  })
})
