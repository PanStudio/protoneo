// Source list and uploads. An upload posts the file, then polls the source
// until parsing ends in ready or failed.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { toItems, toSourceInfo, type SourceInfo } from '../source/adapters'
import { useKernelServices } from '../services'
import type { LoadStatus } from './apps'

export const ACCEPTED_EXTENSIONS = ['.pdf', '.md', '.txt', '.tex', '.zip']
const POLL_MS = 1000
const POLL_LIMIT = 600

export interface UploadOptions {
  onUpdate?: (source: SourceInfo) => void
  sleep?: (ms: number) => Promise<void>
}

export function isAccepted(filename: string): boolean {
  const lower = filename.toLowerCase()
  return ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext))
}

export const useSourcesStore = defineStore('sources', () => {
  const { api } = useKernelServices()

  const items = shallowRef<SourceInfo[]>([])
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)

  let pending: Promise<void> | null = null

  function load(): Promise<void> {
    if (pending) return pending
    status.value = 'loading'
    error.value = null
    pending = (async () => {
      try {
        items.value = toItems(await api.get('/api/v1/sources'), toSourceInfo).items
        status.value = 'ready'
      } catch (cause) {
        if (!(cause instanceof ApiError)) throw cause
        error.value = cause
        status.value = 'error'
      } finally {
        pending = null
      }
    })()
    return pending
  }

  /** Uploads a file and resolves with the source once it is ready or failed. */
  async function upload(file: File, options: UploadOptions = {}): Promise<SourceInfo> {
    const sleep = options.sleep ?? ((ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms)))
    let source = toSourceInfo(await api.upload('/api/v1/sources', { file }))
    options.onUpdate?.(source)
    for (let i = 0; i < POLL_LIMIT && source.status !== 'ready' && source.status !== 'failed'; i++) {
      await sleep(POLL_MS)
      source = toSourceInfo(await api.get('/api/v1/sources/{id}', { path: { id: source.sourceId } }))
      options.onUpdate?.(source)
    }
    items.value = [source, ...items.value.filter((s) => s.sourceId !== source.sourceId)]
    return source
  }

  return { items, status, error, load, upload }
})
