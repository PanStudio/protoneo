// Sidebar width: full, or the 64px rail. The choice for ordinary pages is kept
// per browser. Workspace routes start on the rail; expanding there lasts until
// the next navigation.
import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'

const KEY = 'protoneo.nav.rail'

function readRail(): boolean {
  try {
    return window.localStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

export const useNavStore = defineStore('nav', () => {
  const pinned = ref(readRail())
  const workspace = ref(false)
  const override = ref<boolean | null>(null)

  watch(pinned, (v) => {
    try {
      if (v) window.localStorage.setItem(KEY, '1')
      else window.localStorage.removeItem(KEY)
    } catch {
      // Storage can be unavailable; the choice still applies this session.
    }
  })

  const rail = computed(() => override.value ?? (workspace.value || pinned.value))

  /** Called on every navigation with the route's workspace flag. */
  function enter(isWorkspace: boolean): void {
    workspace.value = isWorkspace
    override.value = null
  }

  function toggle(): void {
    if (workspace.value) override.value = !rail.value
    else pinned.value = !pinned.value
  }

  return { rail, toggle, enter }
})
