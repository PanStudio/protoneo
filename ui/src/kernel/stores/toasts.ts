// Transient notices for the outcome of an action (saved, exported, failed).
// Errors that block a page render in place; toasts are for side effects. A
// toast carries its actor's ink: solid for what you did, hatched for what a
// machine finished. Errors stay until dismissed.
import { defineStore } from 'pinia'
import { ref } from 'vue'

export type ToastTone = 'info' | 'ok' | 'bad'
export type ToastActor = 'you' | 'machine'

export interface ToastAction {
  label: string
  run: () => void
}

export interface Toast {
  id: number
  tone: ToastTone
  text: string
  actor: ToastActor
  action: ToastAction | null
}

export interface ToastOptions {
  /** Milliseconds before it leaves; 0 keeps it. Errors default to 0, others to 6000. */
  ms?: number
  actor?: ToastActor
  action?: ToastAction
}

export const TOAST_MS = 6000

export const useToastsStore = defineStore('toasts', () => {
  const items = ref<Toast[]>([])
  let next = 1

  function dismiss(id: number): void {
    items.value = items.value.filter((t) => t.id !== id)
  }

  function push(text: string, tone: ToastTone = 'info', options: number | ToastOptions = {}): number {
    const opts = typeof options === 'number' ? { ms: options } : options
    const ms = opts.ms ?? (tone === 'bad' ? 0 : TOAST_MS)
    const id = next++
    const toast: Toast = { id, tone, text, actor: opts.actor ?? 'you', action: opts.action ?? null }
    items.value = [...items.value.slice(-3), toast]
    if (ms > 0) setTimeout(() => dismiss(id), ms)
    return id
  }

  return { items, push, dismiss }
})
