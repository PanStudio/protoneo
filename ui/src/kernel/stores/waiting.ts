// What waits on the human, in one list (spec 09, the drive bar and Home): each
// served app's own waiting items, then the runs awaiting a human that no app
// lists. The drive bar and Home read this one store, so their counts agree.
import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { useKernelServices } from '../services'
import type { AppWaiting, AppWaitingItem, AppWaitingRead, NavApp } from '../shell/registry'
import { useAppsStore } from './apps'
import { useRunsStore } from './runs'

export interface WaitingEntry extends AppWaitingItem {
  /** The app's navigation label, or "Runs". */
  from: string
}

/** Where an item waits, in words: the app, then the place inside it. */
export const placeOf = (i: WaitingEntry): string => [i.from, i.where].filter(Boolean).join(' · ')

export const useWaitingStore = defineStore('waiting', () => {
  const { apps: registry } = useKernelServices()
  const apps = useAppsStore()
  const runs = useRunsStore()
  const listed = shallowRef<WaitingEntry[]>([])
  const status = ref<'idle' | 'loading' | 'ready'>('idle')
  /** The last read missed a list, so the count may be short: never say "nothing" then. */
  const unread = ref(false)
  let last = 0

  const owners = computed(() => apps.nav.filter((a) => a.waiting))
  const owned = computed(() => new Set(owners.value.map((a) => a.name)))
  const items = computed<WaitingEntry[]>(() => [
    ...listed.value,
    ...runs.waiting
      .filter((r) => !owned.value.has(r.app))
      .map((r) => ({ id: r.runId, title: r.title || r.runId, action: 'Answer the run', say: 'The run waits on your answer', to: `/runs/${r.runId}`, from: 'Runs', where: r.app, since: r.createdAt })),
  ])
  const count = computed(() => items.value.length)
  let inflight: Promise<void> | null = null

  // Each app's read, its code loaded once. Code that failed to load is tried again.
  const readers = new Map<string, Promise<AppWaitingRead>>()
  function readerOf(name: string, waiting: AppWaiting): Promise<AppWaitingRead> {
    let reader = readers.get(name)
    if (!reader) {
      reader = waiting()
      readers.set(name, reader)
      reader.catch(() => readers.delete(name))
    }
    return reader
  }

  /** One app's items, or what it last listed when the read fails. */
  async function listOf(app: NavApp, reader: AppWaitingRead | null): Promise<{ items: WaitingEntry[]; missed: boolean }> {
    let got: AppWaitingItem[] | null = null
    try {
      got = reader ? await reader() : null
    } catch {
      got = null
    }
    const items = (got ?? listed.value.filter((i) => i.from === app.label)).map((i) => ({ ...i, from: app.label }))
    return { items, missed: !got }
  }

  /** Reads again at most every 15 seconds unless forced. One read at a time. */
  function load(force = false): Promise<void> {
    if (inflight) return inflight
    if (!force && Date.now() - last < 15000) return Promise.resolve()
    last = Date.now()
    if (status.value === 'idle') status.value = 'loading'
    inflight = (async () => {
      // The apps' code loads beside the manifests; it asks the server nothing.
      for (const entry of registry) if (entry.waiting) void readerOf(entry.name, entry.waiting)
      // The owners are the served apps; reading before the manifests arrive
      // would report an empty list as "nothing waits on you".
      if (apps.status === 'idle' || apps.status === 'loading') await apps.load()
      if (apps.error?.status === 401) {
        // Signed out: the sign-in page takes over, and every read would say so again.
        unread.value = true
        status.value = 'ready'
        return
      }
      const owning = owners.value
      const code = await Promise.all(owning.map((a) => readerOf(a.name, a.waiting!).catch(() => null)))
      // Every list and the runs are asked in one beat, so they travel as one request.
      const [lists, read] = await Promise.all([Promise.all(owning.map((a, i) => listOf(a, code[i] ?? null))), runs.loadLive()])
      listed.value = lists.flatMap((l) => l.items)
      unread.value = apps.status === 'error' || lists.some((l) => l.missed) || !read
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

  return { items, count, status, unread, load, nudge }
})
