// What waits on the human, in one list (spec 09, the drive bar and Home): each
// served app's own waiting items, then the runs awaiting a human that no app
// lists. The drive bar and Home read this one store, so their counts agree.
import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import type { AppWaitingItem } from '../shell/registry'
import { useAppsStore } from './apps'
import { useRunsStore } from './runs'

export interface WaitingEntry extends AppWaitingItem {
  /** The app's navigation label, or "Runs". */
  from: string
}

export const useWaitingStore = defineStore('waiting', () => {
  const apps = useAppsStore()
  const runs = useRunsStore()
  const listed = shallowRef<WaitingEntry[]>([])
  const status = ref<'idle' | 'loading' | 'ready'>('idle')
  let last = 0

  const owners = computed(() => apps.nav.filter((a) => a.waiting))
  const owned = computed(() => new Set(owners.value.map((a) => a.name)))
  const items = computed<WaitingEntry[]>(() => [
    ...listed.value,
    ...runs.waiting
      .filter((r) => !owned.value.has(r.app))
      .map((r) => ({ id: r.runId, title: r.title || r.runId, action: 'Answer the run', to: `/runs/${r.runId}`, from: 'Runs', where: r.app, since: r.createdAt })),
  ])
  const count = computed(() => items.value.length)

  /** Reads again at most every 15 seconds unless forced. */
  async function load(force = false): Promise<void> {
    if (!force && Date.now() - last < 15000) return
    last = Date.now()
    if (status.value === 'idle') status.value = 'loading'
    const lists = await Promise.all(
      owners.value.map(async (a) => (await a.waiting!().catch(() => [] as AppWaitingItem[])).map((i) => ({ ...i, from: a.label }))),
    )
    listed.value = lists.flat()
    await Promise.all([runs.loadWaiting(), runs.loadActive()])
    status.value = 'ready'
  }

  return { items, count, status, load }
})
