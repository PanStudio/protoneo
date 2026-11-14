// The judging keys (spec 09), live while the review is on screen. j and k walk
// the answers; a, x and u act on the one in hand as its own buttons would; e
// edits it and o opens its first passage in the paper. They rest while you
// type and while a dialog is open, as every page key does.
import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import { useShortcutsStore } from '../../../kernel/shell/shortcuts'
import type { Worksheet } from './api'
import type { JudgeAct } from './judging'

export const REVIEW_KEYS = 'Your review'

export interface JudgeHands {
  move(fieldId: string): void | Promise<void>
  act(fieldId: string, act: JudgeAct): void
  edit(fieldId: string): void
  open(fieldId: string): void
  /** Said when a key needs an answer in hand and there is none. */
  idle(): void
}

export function useJudgeKeys(sheet: Readonly<Ref<Worksheet | null>>, hands: JudgeHands) {
  const shortcuts = useShortcutsStore()
  const current = ref<string | null>(null)

  function step(by: 1 | -1): void {
    const ids = sheet.value?.fields.map((f) => f.fieldId) ?? []
    if (!ids.length) return
    const at = current.value ? ids.indexOf(current.value) : -1
    const next = at < 0 ? ids[by > 0 ? 0 : ids.length - 1]! : ids[Math.min(ids.length - 1, Math.max(0, at + by))]!
    current.value = next
    void hands.move(next)
  }

  const inHand = (run: (fieldId: string) => void) => () => (current.value ? run(current.value) : hands.idle())
  const keys: [string, string, () => void][] = [
    ['j', 'Next answer', () => step(1)],
    ['k', 'Previous answer', () => step(-1)],
    ['a', "Accept the draft, or take the panel's rating", inHand((id) => hands.act(id, 'accept'))],
    ['e', 'Edit the answer in hand', inHand(hands.edit)],
    ['x', 'Set the draft aside', inHand((id) => hands.act(id, 'aside'))],
    ['u', 'Undo an accept, a set-aside or your rating', inHand((id) => hands.act(id, 'undo'))],
    ['o', 'Open its first passage in the paper', inHand(hands.open)],
  ]

  let off: (() => void)[] = []
  onMounted(() => {
    off = keys.map(([k, label, run], order) => shortcuts.register({ id: `review-judge-${k}`, keys: k, display: k, label, group: REVIEW_KEYS, order, run }))
  })
  onBeforeUnmount(() => off.forEach((f) => f()))

  return { current }
}
