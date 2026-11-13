// Global keyboard shortcut registry with chord support and editable-element guards.
// Avoids browser and PDF viewer keys and yields whenever another handler calls preventDefault().
import { useEventListener } from '@vueuse/core'
import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'

export interface ShortcutEntry {
  id: string
  /** Key pattern: "mod+k", "?", or two-key chord "g h". */
  keys: string
  display: string
  label: string
  group: string
  allowInInputs?: boolean
  /** Place within its group; lower first, unordered last. */
  order?: number
  run: () => void
}

/** The group every "go to" chord shares; listed after a page's own keys and General. */
export const GO_TO = 'Go to'

export interface NavChord {
  keys: string
  label: string
  to: string
}

/** Go-to chords in sidebar order: Home, each app's links as g 1 to g 9, then the workbench. */
export function navChords(apps: readonly { label: string; to: string | null; links: readonly { label: string; to: string }[] }[]): NavChord[] {
  const own = apps
    .flatMap((a) => (a.links.length ? a.links : a.to ? [{ label: a.label, to: a.to }] : []))
    .slice(0, 9)
    .map((l, i) => ({ keys: `g ${i + 1}`, label: l.label, to: l.to }))
  return [
    { keys: 'g h', label: 'Home', to: '/' },
    ...own,
    { keys: 'g r', label: 'Runs', to: '/runs' },
    { keys: 'g s', label: 'Sources', to: '/sources' },
    { keys: 'g ,', label: 'Settings', to: '/settings' },
  ]
}

const CHORD_TIMEOUT_MS = 900

export function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  if (target.isContentEditable) return true
  const tag = target.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT'
}

function normalizeSingle(event: KeyboardEvent): string {
  const mod = event.metaKey || event.ctrlKey
  const key = event.key.toLowerCase()
  if (mod && !event.altKey && !event.shiftKey) return `mod+${key}`
  if (!mod && !event.altKey && event.key === '?') return '?'
  if (!mod && !event.altKey && !event.shiftKey && key.length === 1) return key
  return ''
}

export const useShortcutsStore = defineStore('shortcuts', () => {
  const helpOpen = ref(false)
  const map = shallowRef<Record<string, ShortcutEntry>>({})
  let chordPrefix = ''
  let chordTimer: ReturnType<typeof setTimeout> | null = null
  let listening = false

  function clearChord(): void {
    chordPrefix = ''
    if (chordTimer) {
      clearTimeout(chordTimer)
      chordTimer = null
    }
  }

  function onKeydown(event: KeyboardEvent): void {
    if (event.defaultPrevented) return
    const token = normalizeSingle(event)
    if (!token) {
      clearChord()
      return
    }
    const entries = Object.values(map.value)
    const inInput = isEditableTarget(event.target)
    const modalOpen = Boolean(document.querySelector('[role="dialog"]'))
    // Yield `?` to an active reading surface when one is visible so its contextual key sheet opens.
    if (token === '?' && !modalOpen && (document.querySelector('.room')?.getClientRects().length ?? 0) > 0) {
      clearChord()
      return
    }
    if (modalOpen && !token.startsWith('mod+')) {
      clearChord()
      return
    }

    if (chordPrefix && !inInput) {
      const candidate = `${chordPrefix} ${token}`
      clearChord()
      const match = entries.find((e) => e.keys === candidate)
      if (match) {
        event.preventDefault()
        match.run()
        return
      }
    }

    const direct = entries.find((e) => e.keys === token && (!inInput || e.allowInInputs))
    if (direct) {
      clearChord()
      event.preventDefault()
      direct.run()
      return
    }

    if (!inInput && entries.some((e) => e.keys.startsWith(`${token} `))) {
      chordPrefix = token
      if (chordTimer) clearTimeout(chordTimer)
      chordTimer = setTimeout(clearChord, CHORD_TIMEOUT_MS)
    }
  }

  function ensureListening(): void {
    if (listening || typeof window === 'undefined') return
    listening = true
    useEventListener(window, 'keydown', onKeydown)
  }

  function register(entry: ShortcutEntry): () => void {
    ensureListening()
    map.value = { ...map.value, [entry.id]: entry }
    return () => {
      const next = { ...map.value }
      delete next[entry.id]
      map.value = next
    }
  }

  // A page's own keys first, then General, then Go to.
  const groups = computed(() => {
    const byGroup = new Map<string, ShortcutEntry[]>()
    for (const item of Object.values(map.value)) {
      const list = byGroup.get(item.group) ?? []
      list.push(item)
      byGroup.set(item.group, list)
    }
    const rank = (g: string) => (g === GO_TO ? 2 : g === 'General' ? 1 : 0)
    const at = (e: ShortcutEntry) => e.order ?? Number.MAX_SAFE_INTEGER
    return [...byGroup.entries()]
      .sort(([a], [b]) => rank(a) - rank(b))
      .map(([group, items]) => ({ group, items: [...items].sort((a, b) => at(a) - at(b)) }))
  })

  return { helpOpen, groups, register, onKeydown }
})
