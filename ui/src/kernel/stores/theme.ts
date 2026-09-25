// Theme preference: follow the system, or force light or dark. The choice is
// stamped on <html data-theme> (theme.css reads it) and kept per browser.
import { defineStore } from 'pinia'
import { ref, watch } from 'vue'

export type ThemeChoice = 'system' | 'light' | 'dark'
const KEY = 'protoneo.theme'

function readChoice(): ThemeChoice {
  try {
    const v = window.localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch {
    return 'system'
  }
}

export function applyTheme(choice: ThemeChoice, root: HTMLElement = document.documentElement): void {
  if (choice === 'system') root.removeAttribute('data-theme')
  else root.setAttribute('data-theme', choice)
}

function systemDark(): boolean {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false
}

export const useThemeStore = defineStore('theme', () => {
  const choice = ref<ThemeChoice>(readChoice())
  applyTheme(choice.value)
  watch(choice, (c) => {
    applyTheme(c)
    try {
      if (c === 'system') window.localStorage.removeItem(KEY)
      else window.localStorage.setItem(KEY, c)
    } catch {
      // Storage can be unavailable (private mode); the choice still applies this session.
    }
  })

  function isDark(): boolean {
    return choice.value === 'dark' || (choice.value === 'system' && systemDark())
  }

  /** Flips between light and dark from whatever is showing now. */
  function toggle(): void {
    choice.value = isDark() ? 'light' : 'dark'
  }

  return { choice, toggle, isDark }
})
