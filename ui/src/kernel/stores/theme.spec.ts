import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { useThemeStore } from './theme'

describe('theme store', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.documentElement.removeAttribute('data-theme')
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
})
