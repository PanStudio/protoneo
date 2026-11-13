// Whether this ProtoNeo server answers (spec 09, out of touch). The API client
// reports a request that never reached it; from then on the store asks
// /health on a widening interval until the server answers again, then counts
// one more `epoch`, so every reader that listens reads again.
import { defineStore } from 'pinia'
import { onScopeDispose, ref, watch } from 'vue'
import { useKernelServices } from '../services'

const FIRST_MS = 2000
const LAST_MS = 30000

export const useConnectionStore = defineStore('connection', () => {
  const { api } = useKernelServices()
  const lost = ref(false)
  /** Whether it has answered once since this page loaded. */
  const heard = ref(false)
  /** When the server stopped answering, in ms since the epoch. */
  const lostAt = ref<number | null>(null)
  /** When the next ask is due, for a countdown. */
  const nextTry = ref<number | null>(null)
  const trying = ref(false)
  /** Counts the server's returns; readers watch it to read again. */
  const epoch = ref(0)
  let attempt = 0
  let timer: ReturnType<typeof setTimeout> | null = null

  function clear(): void {
    if (timer) clearTimeout(timer)
    timer = null
  }

  function schedule(): void {
    clear()
    const wait = Math.min(LAST_MS, FIRST_MS * 2 ** attempt++)
    nextTry.value = Date.now() + wait
    timer = setTimeout(() => void retry(), wait)
  }

  function unreachable(): void {
    if (lost.value) return
    lost.value = true
    lostAt.value = Date.now()
    attempt = 0
    schedule()
  }

  function reached(): void {
    heard.value = true
    if (!lost.value) return
    clear()
    lost.value = false
    lostAt.value = null
    nextTry.value = null
    epoch.value++
  }

  /** Asks now. Any answer, even a refusal, means the server is back. */
  async function retry(): Promise<void> {
    if (!lost.value || trying.value) return
    clear()
    trying.value = true
    nextTry.value = null
    try {
      await api.get('/api/v1/health')
    } catch {
      // The client has already said whether it reached the server.
    } finally {
      trying.value = false
      if (lost.value) schedule()
    }
  }

  if (typeof window !== 'undefined') {
    const offline = () => unreachable()
    const online = () => void retry()
    window.addEventListener('offline', offline)
    window.addEventListener('online', online)
    onScopeDispose(() => {
      window.removeEventListener('offline', offline)
      window.removeEventListener('online', online)
      clear()
    })
  }

  return { lost, heard, lostAt, nextTry, trying, epoch, unreachable, reached, retry }
})

/** Runs `read` each time the server answers again, for as long as the caller lives. */
export function useOnReconnect(read: () => unknown): void {
  const connection = useConnectionStore()
  watch(() => connection.epoch, () => void read())
}
