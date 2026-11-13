// The reading room's keys. Single letters, no modifiers but Shift, never while typing.
import { onBeforeUnmount, onMounted } from 'vue'

export type RoomAction =
  | 'next' | 'previous'
  | 'next-section' | 'previous-section'
  | 'search' | 'note' | 'ask' | 'define'
  | 'next-figure' | 'previous-figure'
  | 'help' | 'alone' | 'outline' | 'leave'
  | 'zoom-in' | 'zoom-out' | 'fit'

export const ROOM_KEYS: readonly { keys: string; action: RoomAction; label: string; shown?: string }[] = [
  { keys: 'j', action: 'next', label: 'Next marked passage; in Notes or Ask, the next note or answer' },
  { keys: 'k', action: 'previous', label: 'Previous marked passage, note or answer' },
  { keys: 'J', action: 'next-section', label: 'Next section, from any tab', shown: 'Shift j' },
  { keys: 'K', action: 'previous-section', label: 'Previous section, from any tab', shown: 'Shift k' },
  { keys: ']', action: 'next-figure', label: 'Next figure or table' },
  { keys: '[', action: 'previous-figure', label: 'Previous figure or table' },
  { keys: '/', action: 'search', label: 'Find in the text' },
  { keys: 'n', action: 'note', label: 'Note on the selection or passage' },
  { keys: 'a', action: 'ask', label: 'Ask about the selection or passage' },
  { keys: 'd', action: 'define', label: 'Define the selected term' },
  { keys: 'f', action: 'alone', label: 'Read: the page alone' },
  { keys: 'o', action: 'outline', label: 'Open or fold the contents' },
  { keys: '+', action: 'zoom-in', label: 'Zoom in, as a pinch or Ctrl-wheel does' },
  { keys: '-', action: 'zoom-out', label: 'Zoom out', shown: '−' },
  { keys: '0', action: 'fit', label: 'Fit the page to the pane' },
  { keys: '?', action: 'help', label: 'These keys' },
  { keys: 'Esc', action: 'leave', label: 'Close a menu, leave focus, fold the side pane' },
]

// = shares + its key on most layouts, so either zooms in without Shift.
const BY_KEY = new Map<string, RoomAction>([...ROOM_KEYS.map((k) => [k.keys === 'Esc' ? 'Escape' : k.keys, k.action] as const), ['=', 'zoom-in']])

function typing(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  return target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)
}

export function roomAction(event: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey' | 'target' | 'defaultPrevented'>): RoomAction | null {
  if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return null
  if (typing(event.target) && event.key !== 'Escape') return null
  return BY_KEY.get(event.key) ?? null
}

/** Esc in the room's own text box leaves it, so the next letter is a key again. */
export function leaveField(room: HTMLElement | null): boolean {
  const at = document.activeElement
  if (!(at instanceof HTMLElement) || !room?.contains(at) || !typing(at)) return false
  at.blur()
  return true
}

/** Listens while mounted; `active` lets a hidden room ignore keys meant for another tab. */
export function useRoomKeys(active: () => boolean, run: (action: RoomAction) => boolean | void): void {
  function onKey(event: KeyboardEvent): void {
    if (!active()) return
    const action = roomAction(event)
    // An open modal dialog owns every key, Escape included: closing it must not
    // also leave focus mode behind it.
    if (!action || document.querySelector('[role="dialog"][aria-modal="true"]')) return
    if (run(action) !== false) event.preventDefault()
  }
  onMounted(() => window.addEventListener('keydown', onKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
}
