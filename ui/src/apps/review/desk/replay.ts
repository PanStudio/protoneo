// Replaying a run's record: one event at a time in ledger order, so the trail,
// the argument map and the ledger show the record as it stood at each step.
import { computed, getCurrentScope, onScopeDispose, ref, type Ref, type UnwrapNestedRefs } from 'vue'
import type { LedgerEntry } from '../../../kernel/run/adapters'

/** How long each event holds the stage at normal speed. */
export const STEP_MS = 900
export const SPEEDS = [1, 3] as const
export type Speed = (typeof SPEEDS)[number]

export function inOrder(events: readonly LedgerEntry[]): LedgerEntry[] {
  return [...events].sort((a, b) => a.seq - b.seq)
}

export function useReplay(events: () => readonly LedgerEntry[]) {
  const order = computed(() => inOrder(events()))
  /** The event the record stands at, or null for now (the whole record). */
  const at: Ref<number | null> = ref(null)
  const playing = ref(false)
  const speed = ref<Speed>(1)
  let timer: ReturnType<typeof setTimeout> | null = null

  const current = computed(() => (at.value === null ? null : (order.value[at.value] ?? null)))

  function halt(): void {
    if (timer) clearTimeout(timer)
    timer = null
  }

  function tick(): void {
    halt()
    if (!playing.value) return
    timer = setTimeout(() => {
      const last = order.value.length - 1
      if (at.value === null || at.value >= last) return pause()
      at.value += 1
      if (at.value >= last) return pause()
      tick()
    }, STEP_MS / speed.value)
  }

  function seek(index: number): void {
    const last = order.value.length - 1
    if (last < 0) return
    at.value = Math.min(last, Math.max(0, index))
    tick()
  }

  /** Stands the record at one event, paused, so play continues from there. */
  function standAt(eventId: string): void {
    const index = order.value.findIndex((e) => e.eventId === eventId)
    if (index < 0) return
    playing.value = false
    seek(index)
  }

  function play(): void {
    if (!order.value.length) return
    // From the end, or from now, a replay starts at the first event.
    if (at.value === null || at.value >= order.value.length - 1) at.value = 0
    playing.value = true
    tick()
  }

  function pause(): void {
    playing.value = false
    halt()
  }

  function toggle(): void {
    if (playing.value) pause()
    else play()
  }

  function step(dir: 1 | -1): void {
    pause()
    seek(at.value === null ? (dir > 0 ? 0 : order.value.length - 1) : at.value + dir)
  }

  /** Back to the whole record. */
  function stop(): void {
    pause()
    at.value = null
  }

  function setSpeed(next: Speed): void {
    speed.value = next
    tick()
  }

  if (getCurrentScope()) onScopeDispose(halt)

  return { order, at, current, playing, speed, play, pause, toggle, step, seek, standAt, stop, setSpeed }
}

export type Replay = ReturnType<typeof useReplay>
/** A replay inside `reactive()`, as a template reads it. */
export type ReplayState = UnwrapNestedRefs<Replay>
