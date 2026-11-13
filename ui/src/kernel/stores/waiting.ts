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
  let inflight: Promise<void> | null = null

  /** Reads again at most every 15 seconds unless forced. One read at a time. */
  function load(force = false): Promise<void> {
    if (inflight) return inflight
    if (!force && Date.now() - last < 15000) return Promise.resolve()
    last = Date.now()
    if (status.value === 'idle') status.value = 'loading'
    inflight = (async () => {
      // The owners are the served apps; reading before the manifests arrive
      // would report an empty list as "nothing waits on you".
      if (apps.status === 'idle' || apps.status === 'loading') await apps.load()
      const lists = await Promise.all(
        owners.value.map(async (a) => (await a.waiting!().catch(() => [] as AppWaitingItem[])).map((i) => ({ ...i, from: a.label }))),
      )
      await Promise.all([runs.loadWaiting(), runs.loadActive()])
      listed.value = lists.flat()
      status.value = 'ready'
    })().finally(() => {
      inflight = null
    })
    return inflight
  }

  /** After a write: read again a beat later, past the apps' shared-read caches
   * (1.5 s, stamped at read start), so the answer postdates the write. */
  let nudged: ReturnType<typeof setTimeout> | null = null
  function nudge(): void {
    if (nudged) clearTimeout(nudged)
    nudged = setTimeout(() => {
      nudged = null
      void load(true)
    }, 1600)
  }

  return { items, count, status, load, nudge }
})
