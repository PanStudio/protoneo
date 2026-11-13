// Run list for the /runs page, paged with the server cursor.
import { defineStore } from 'pinia'
import { reactive, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { toPage, toRunInfo, type RunInfo } from '../run/adapters'
import { useKernelServices } from '../services'
import type { LoadStatus } from './apps'

export interface RunFilters {
  app?: string
  status?: string
}

const PAGE_SIZE = 50

/** Machine work outside a run that a page is watching: what it is, since when, and where to see it. */
export interface HeldWork {
  id: string
  title: string
  since: string
  to: string
}

export const useRunsStore = defineStore('runs', () => {
  const { api } = useKernelServices()

  const items = shallowRef<RunInfo[]>([])
  const nextCursor = ref<string | null>(null)
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)
  const filters = ref<RunFilters>({})

  async function fetchPage(cursor: string | null): Promise<void> {
    status.value = 'loading'
    error.value = null
    try {
      const query = {
        limit: PAGE_SIZE,
        ...(filters.value.app ? { app: filters.value.app } : {}),
        ...(filters.value.status ? { status: filters.value.status } : {}),
        ...(cursor ? { cursor } : {}),
      }
      // The generated status enum lags the server's; the adapter owns the shape.
      const body = await api.get('/api/v1/runs', { query: query as { limit: number } })
      const page = toPage(body, toRunInfo)
      items.value = cursor ? [...items.value, ...page.items] : page.items
      nextCursor.value = page.nextCursor
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      error.value = cause
      status.value = 'error'
    }
  }

  function load(next: RunFilters = filters.value): Promise<void> {
    filters.value = { ...next }
    return fetchPage(null)
  }

  // Runs waiting for a human, read on their own so a filtered list or a long
  // history never hides them.
  const waiting = shallowRef<RunInfo[]>([])
  const waitingMore = ref(false)

  // A failed read keeps the last list and says so: an empty one would read as
  // nothing waiting.
  /** Whether each list has been read once; until then its count is unknown. */
  const read = reactive({ waiting: false, active: false })
  async function loadWaiting(): Promise<boolean> {
    try {
      const query = { limit: 20, status: 'awaiting_human' }
      const page = toPage(await api.get('/api/v1/runs', { query: query as { limit: number } }), toRunInfo)
      waiting.value = page.items
      waitingMore.value = page.nextCursor !== null
      read.waiting = true
      return true
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      return false
    }
  }

  // Runs at work right now, for the drive bar: what the machines are doing.
  const active = shallowRef<RunInfo[]>([])
  async function loadActive(): Promise<boolean> {
    try {
      const page = toPage(await api.get('/api/v1/runs', { query: { limit: 20, status: 'running' } as { limit: number } }), toRunInfo)
      active.value = page.items
      read.active = true
      return true
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      return false
    }
  }

  // Machine work a page watches that is not a run, such as reading a paper in.
  // The page holds it while it lasts and lets go when it ends or the page closes.
  const held = shallowRef<HeldWork[]>([])
  function hold(work: HeldWork): void {
    held.value = [...held.value.filter((h) => h.id !== work.id), work]
  }
  function release(id: string): void {
    if (held.value.some((h) => h.id === id)) held.value = held.value.filter((h) => h.id !== id)
  }

  function loadMore(): Promise<void> {
    return nextCursor.value ? fetchPage(nextCursor.value) : Promise.resolve()
  }

  return { items, nextCursor, status, error, filters, waiting, waitingMore, read, active, held, hold, release, load, loadMore, loadWaiting, loadActive }
})
