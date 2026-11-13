import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { useThemeStore } from './theme'

describe('theme store', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.documentElement.removeAttribute('data-theme')
    document.documentElement.removeAttribute('data-density')
    document.documentElement.style.removeProperty('--pn-scale')
    setActivePinia(createPinia())
  })

  it('follows the system until the user picks, then stamps and remembers the pick', async () => {
    const theme = useThemeStore()
    expect(theme.choice).toBe('system')
    expect(document.documentElement.hasAttribute('data-theme')).toBe(false)

    theme.toggle()
    await nextTick()
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
    expect(window.localStorage.getItem('protoneo.theme')).toBe('dark')

    theme.choice = 'system'
    await nextTick()
    expect(document.documentElement.hasAttribute('data-theme')).toBe(false)
    expect(window.localStorage.getItem('protoneo.theme')).toBeNull()
  })

  it('restores a stored pick on load', () => {
    window.localStorage.setItem('protoneo.theme', 'light')
    useThemeStore()
    expect(document.documentElement.getAttribute('data-theme')).toBe('light')
  })

  it('wires Compact, Default and Large display size to --pn-scale', async () => {
    const theme = useThemeStore()
    expect(theme.size).toBe('default')
    expect(document.documentElement.style.getPropertyValue('--pn-scale')).toBe('')

    theme.size = 'large'
    await nextTick()
    expect(document.documentElement.style.getPropertyValue('--pn-scale')).toBe('1.15')
    expect(window.localStorage.getItem('protoneo.size')).toBe('large')

    theme.size = 'compact'
    await nextTick()
    expect(document.documentElement.style.getPropertyValue('--pn-scale')).toBe('0.9')

    theme.size = 'default'
    await nextTick()
    expect(document.documentElement.style.getPropertyValue('--pn-scale')).toBe('')
    expect(window.localStorage.getItem('protoneo.size')).toBeNull()
  })

  it('persists layout density on data-density via useStorage', async () => {
    const theme = useThemeStore()
    expect(theme.density).toBe('comfortable')
    expect(document.documentElement.getAttribute('data-density')).toBe('comfortable')

    theme.density = 'compact'
    await nextTick()
    expect(document.documentElement.getAttribute('data-density')).toBe('compact')
    expect(window.localStorage.getItem('protoneo.density')).toBe('compact')
  })
})
