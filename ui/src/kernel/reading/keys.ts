// The reading room's keys. Single letters, no modifiers but Shift, never while typing.
import { onBeforeUnmount, onMounted } from 'vue'

export type RoomAction =
  | 'next' | 'previous'
  | 'next-section' | 'previous-section'
  | 'search' | 'note' | 'ask' | 'define'
  | 'next-figure' | 'previous-figure'
  | 'help' | 'alone' | 'outline' | 'leave'
  | 'zoom-in' | 'zoom-out' | 'fit'

interface RoomKey {
  key: string
  action: RoomAction
  shown?: string
}

/** The keys as the "?" sheet sets them out: by what they act on, a key and its reverse on one line. */
export const KEY_GROUPS: readonly { title: string; rows: readonly { keys: readonly RoomKey[]; label: string }[] }[] = [
  {
    title: 'Move',
    rows: [
      { keys: [{ key: 'j', action: 'next' }, { key: 'k', action: 'previous' }], label: 'Next or previous marked passage; in Notes or Ask, note or answer' },
      { keys: [{ key: 'J', action: 'next-section', shown: '⇧J' }, { key: 'K', action: 'previous-section', shown: '⇧K' }], label: 'Next or previous section, from any tab' },
      { keys: [{ key: ']', action: 'next-figure' }, { key: '[', action: 'previous-figure' }], label: 'Next or previous figure or table' },
    ],
  },
  {
    title: 'Work on a passage',
    rows: [
      { keys: [{ key: '/', action: 'search' }], label: 'Find in the text; Enter steps through the finds' },
      { keys: [{ key: 'n', action: 'note' }], label: 'Note on the selection or passage' },
      { keys: [{ key: 'a', action: 'ask' }], label: 'Ask about the selection or passage' },
      { keys: [{ key: 'd', action: 'define' }], label: 'Define the selected term' },
    ],
  },
  {
    title: 'The page',
    rows: [
      { keys: [{ key: 'f', action: 'alone' }], label: 'Read the page alone' },
      { keys: [{ key: 'o', action: 'outline' }], label: 'Open or fold the contents' },
      { keys: [{ key: '+', action: 'zoom-in' }, { key: '-', action: 'zoom-out', shown: '−' }], label: 'Zoom in or out, as a pinch or Ctrl-wheel does' },
      { keys: [{ key: '0', action: 'fit' }], label: 'Fit the page to the pane' },
    ],
  },
  {
    title: 'The room',
    rows: [
      { keys: [{ key: '?', action: 'help' }], label: 'These keys' },
      { keys: [{ key: 'Esc', action: 'leave' }], label: 'Close a menu, leave a field or focus, fold the side pane' },
    ],
  },
]

const ROOM_KEYS = KEY_GROUPS.flatMap((g) => g.rows.flatMap((r) => r.keys))
// = shares + its key on most layouts, so either zooms in without Shift.
const BY_KEY = new Map<string, RoomAction>([...ROOM_KEYS.map((k) => [k.key === 'Esc' ? 'Escape' : k.key, k.action] as const), ['=', 'zoom-in']])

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
