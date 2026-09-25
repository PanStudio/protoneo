// Transient notices for the outcome of an action (saved, exported, failed).
// Errors that block a page render in place; toasts are for side effects.
import { defineStore } from 'pinia'
import { ref } from 'vue'

export type ToastTone = 'info' | 'ok' | 'bad'

export interface Toast {
  id: number
  tone: ToastTone
  text: string
}

export const useToastsStore = defineStore('toasts', () => {
  const items = ref<Toast[]>([])
  let next = 1

  function dismiss(id: number): void {
    items.value = items.value.filter((t) => t.id !== id)
  }

  function push(text: string, tone: ToastTone = 'info', ms = tone === 'bad' ? 8000 : 4000): number {
    const id = next++
    items.value = [...items.value.slice(-3), { id, tone, text }]
    if (ms > 0) setTimeout(() => dismiss(id), ms)
    return id
  }

  return { items, push, dismiss }
})
