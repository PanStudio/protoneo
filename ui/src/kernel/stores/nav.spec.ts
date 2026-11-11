import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { useNavStore } from './nav'

describe('nav store', () => {
  beforeEach(() => {
    window.localStorage.clear()
    setActivePinia(createPinia())
  })

  it('remembers the rail for ordinary pages and starts workspaces on it for one visit', async () => {
    const nav = useNavStore()
    nav.enter(false)
    expect(nav.rail).toBe(false)
    nav.toggle()
    await nextTick()
    expect(window.localStorage.getItem('protoneo.nav.rail')).toBe('1')

    nav.toggle()
    nav.enter(true)
    expect(nav.rail).toBe(true)
    nav.toggle()
    expect(nav.rail).toBe(false)
    nav.enter(true)
    expect(nav.rail).toBe(true)
    nav.enter(false)
    expect(nav.rail).toBe(false)
  })
})
