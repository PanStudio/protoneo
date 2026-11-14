// What waits on the human, in one list (spec 09, the drive bar and Home): each
// served app's own waiting items, then the runs awaiting a human that no app
// lists. The drive bar and Home read this one store, so their counts agree.
// The same pass reads the machine work apps do outside a run, such as a report
// being written, so "at work" covers it too.
import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import type { AppWaitingItem, AppWorkingItem } from '../shell/registry'
import { useAppsStore } from './apps'
import { useRunsStore } from './runs'

export interface WaitingEntry extends AppWaitingItem {
  /** The app's navigation label, or "Runs". */
  from: string
}

export interface WorkingEntry extends AppWorkingItem {
  /** The app's navigation label. */
  from: string
}

/** Where an item waits, in words: the app, then the place inside it. */
export const placeOf = (i: WaitingEntry): string => [i.from, i.where].filter(Boolean).join(' · ')

export const useWaitingStore = defineStore('waiting', () => {
  const apps = useAppsStore()
  const runs = useRunsStore()
  const listed = shallowRef<WaitingEntry[]>([])
  /** The apps' machine work that is not a run. */
  const working = shallowRef<WorkingEntry[]>([])
  const status = ref<'idle' | 'loading' | 'ready'>('idle')
  /** The last read missed a list, so the count may be short: never say "nothing" then. */
  const unread = ref(false)
  let last = 0

  const owners = computed(() => apps.nav.filter((a) => a.waiting))
  const owned = computed(() => new Set(owners.value.map((a) => a.name)))
  const workers = computed(() => apps.nav.filter((a) => a.working))
  const items = computed<WaitingEntry[]>(() => [
    ...listed.value,
    ...runs.waiting
      .filter((r) => !owned.value.has(r.app))
      .map((r) => ({ id: r.runId, title: r.title || r.runId, action: 'Answer the run', say: 'The run waits on your answer', to: `/runs/${r.runId}`, from: 'Runs', where: r.app, since: r.createdAt })),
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
      let missed = apps.status === 'error'
      // The runs read does not depend on the app lists, so it goes out with them.
      // An app reads its waiting and working lists from one shared read.
      const [lists, read, work] = await Promise.all([
        Promise.all(
          owners.value.map(async (a) => {
            const got = await a.waiting!().catch(() => {
              missed = true
              return null
            })
            return (got ?? listed.value.filter((i) => i.from === a.label)).map((i) => ({ ...i, from: a.label }))
          }),
        ),
        runs.loadLive(),
        // A missed read keeps what the app was last seen doing.
        Promise.all(
          workers.value.map(async (a) => {
            const got = await a.working!().catch(() => null)
            return (got ?? working.value.filter((w) => w.from === a.label)).map((w) => ({ ...w, from: a.label }))
          }),
        ),
      ])
      listed.value = lists.flat()
      working.value = work.flat()
      unread.value = missed || !read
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

  return { items, count, working, status, unread, load, nudge }
})
