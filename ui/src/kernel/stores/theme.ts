// Theme, density, and scale preferences: follow the system or force light/dark,
// pick comfortable or compact layout density, and choose Compact (0.9),
// Default (1) or Large (1.15) UI scale. Choices are stamped on <html> and
// persisted per browser via @vueuse/core useStorage.
import { usePreferredDark, useStorage } from '@vueuse/core'
import { defineStore } from 'pinia'
import { ref, watch } from 'vue'

export type ThemeChoice = 'system' | 'light' | 'dark'
export type SizeChoice = 'compact' | 'default' | 'large'
export type DensityChoice = 'comfortable' | 'compact'

const KEY = 'protoneo.theme'
const SIZE_KEY = 'protoneo.size'
const DENSITY_KEY = 'protoneo.density'

export const SIZE_SCALES: Readonly<Record<SizeChoice, number>> = {
  compact: 0.9,
  default: 1,
  large: 1.15,
}

function readChoice(): ThemeChoice {
  try {
    const v = window.localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch {
    return 'system'
  }
}

function readSize(): SizeChoice {
  try {
    const v = window.localStorage.getItem(SIZE_KEY)
    return v === 'compact' || v === 'large' ? v : 'default'
  } catch {
    return 'default'
  }
}

export function applyTheme(choice: ThemeChoice, root: HTMLElement = document.documentElement): void {
  if (choice === 'system') root.removeAttribute('data-theme')
  else root.setAttribute('data-theme', choice)
}

export function applySize(size: SizeChoice, root: HTMLElement = document.documentElement): void {
  if (size === 'default') root.style.removeProperty('--pn-scale')
  else root.style.setProperty('--pn-scale', String(SIZE_SCALES[size]))
}

export function applyDensity(density: DensityChoice, root: HTMLElement = document.documentElement): void {
  root.setAttribute('data-density', density === 'compact' ? 'compact' : 'comfortable')
}

export const useThemeStore = defineStore('theme', () => {
  const choice = ref<ThemeChoice>(readChoice())
  const size = ref<SizeChoice>(readSize())
  const density = useStorage<DensityChoice>(DENSITY_KEY, 'comfortable', undefined, {
    serializer: {
      read: (v) => (v === 'compact' ? 'compact' : 'comfortable'),
      write: (v) => v,
    },
  })
  const preferredDark = usePreferredDark()

  applyTheme(choice.value)
  applySize(size.value)
  applyDensity(density.value)

  watch(choice, (c) => {
    applyTheme(c)
    try {
      if (c === 'system') window.localStorage.removeItem(KEY)
      else window.localStorage.setItem(KEY, c)
    } catch {
      // Storage can be unavailable; the choice still applies this session.
    }
  })

  watch(size, (s) => {
    applySize(s)
    try {
      if (s === 'default') window.localStorage.removeItem(SIZE_KEY)
      else window.localStorage.setItem(SIZE_KEY, s)
    } catch {
      // Storage can be unavailable; the scale still applies this session.
    }
  })

  watch(density, (d) => applyDensity(d))

  function isDark(): boolean {
    return choice.value === 'dark' || (choice.value === 'system' && preferredDark.value)
  }

  /** Flips between light and dark from whatever is showing now. */
  function toggle(): void {
    choice.value = isDark() ? 'light' : 'dark'
  }

  return { choice, size, density, toggle, isDark }
})
