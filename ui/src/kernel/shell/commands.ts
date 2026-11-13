// Domain-free command palette registry for jumping to places, records, and actions.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'

export interface CommandEntry {
  id: string
  label: string
  group: string
  detail?: string
  icon?: string
  shortcut?: string
  keywords?: readonly string[]
  to?: string
  run?: () => void | Promise<void>
}

export type CommandProvider = () => readonly CommandEntry[] | Promise<readonly CommandEntry[]>

export const useCommandsStore = defineStore('commands', () => {
  const open = ref(false)
  const providers = new Map<string, CommandProvider>()
  const version = ref(0)
  const resolved = shallowRef<CommandEntry[]>([])
  const loading = ref(false)

  function register(id: string, provider: CommandProvider): () => void {
    providers.set(id, provider)
    version.value += 1
    return () => {
      providers.delete(id)
      version.value += 1
    }
  }

  async function refresh(): Promise<void> {
    loading.value = true
    try {
      const lists = await Promise.all(
        [...providers.values()].map(async (fn) => {
          try {
            return await fn()
          } catch {
            return []
          }
        }),
      )
      resolved.value = lists.flat()
    } finally {
      loading.value = false
    }
  }

  function show(): void {
    open.value = true
    void refresh()
  }

  function hide(): void {
    open.value = false
  }

  function toggle(): void {
    if (open.value) hide()
    else show()
  }

  return { open, version, resolved, loading, register, refresh, show, hide, toggle }
})
