// Asking one source questions. A conversation belongs to the source and, when
// opened from a run, to that run's record, which the reader may then cite. The
// answer streams as an unverified draft; only the final exchange counts.
// An app may keep a standing question on a topic of its own: that conversation
// is titled with the topic, so it is found again and never listed with yours.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { useKernelServices } from '../services'
import { useOnReconnect } from '../stores/connection'
import { applyEvent, parseEvent, startLive, type LiveExchange } from './exchange'
import { ANCHOR_LIMITS, anchorProblem, problemText } from './notes'
import type { Conversation, ConversationDetail, LoadStatus, Passage, ReaderExchange, ReaderInfo } from './types'

/** Titles of an app's standing conversations begin with this; they are not the reader's own. */
export const TOPIC_MARK = '§ '

export function readerStoreSetup(sourceId: string, runId: string | null, topic: string | null = null) {
  const title = topic === null ? null : `${TOPIC_MARK}${topic}`
  const mine = (c: Conversation) => !c.title.startsWith(TOPIC_MARK)
  const { api } = useKernelServices()
  const info = shallowRef<ReaderInfo | null>(null)
  const conversations = shallowRef<Conversation[]>([])
  const current = shallowRef<ConversationDetail | null>(null)
  const status = ref<LoadStatus>('idle')
  const error = ref<string | null>(null)
  const live = shallowRef<LiveExchange | null>(null)
  const askError = ref<string | null>(null)
  let controller: AbortController | null = null

  async function load(): Promise<void> {
    if (status.value === 'loading' || status.value === 'ready') return
    status.value = 'loading'
    error.value = null
    try {
      // Neither read waits on the reader's info; the info's error still speaks first.
      // A topic's conversation is found again by its title, exchanges and all, in one read;
      // the reader's own are listed, and the latest is opened.
      const found = title === null ? null : api.get('/api/v1/sources/{id}/conversations/latest', { path: { id: sourceId }, query: { title, run_id: runId ?? undefined } })
      const listed = title !== null ? null : api.get('/api/v1/sources/{id}/conversations', { path: { id: sourceId }, query: { limit: 100 } })
      found?.catch(() => undefined)
      listed?.catch(() => undefined)
      info.value = await api.get('/api/v1/reader')
      if (found) {
        const detail = await found
        conversations.value = detail ? [detail] : []
        if (detail) show(detail)
      }
      if (listed) {
        const page = await listed
        conversations.value = page.items.filter(mine).sort((a, b) => b.updated_at.localeCompare(a.updated_at))
        const latest = conversations.value.find((c) => (c.run_id ?? null) === runId)
        if (latest) await open(latest.conversation_id)
      }
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      status.value = cause.status === 501 ? 'unavailable' : 'error'
      error.value = problemText(cause)
    }
  }

  async function open(conversationId: string): Promise<void> {
    show(await api.get('/api/v1/conversations/{conversation_id}', { path: { conversation_id: conversationId } }))
  }

  function show(detail: ConversationDetail): void {
    current.value = { ...detail, exchanges: [...detail.exchanges].sort((a, b) => a.seq - b.seq) }
  }

  function startOver(): void {
    if (live.value && !live.value.finished) return
    current.value = null
    live.value = null
    askError.value = null
  }

  async function ensureConversation(question: string): Promise<ConversationDetail> {
    if (current.value) return current.value
    const made = await api.post('/api/v1/sources/{id}/conversations', {
      path: { id: sourceId },
      body: { run_id: runId, title: title ?? (question.length > 80 ? `${question.slice(0, 79)}…` : question) },
    })
    conversations.value = [made, ...conversations.value]
    current.value = { ...made, exchanges: [] }
    return current.value
  }

  function keep(exchange: ReaderExchange): void {
    if (!current.value) return
    const others = current.value.exchanges.filter((e) => e.exchange_id !== exchange.exchange_id)
    current.value = { ...current.value, exchanges: [...others, exchange].sort((a, b) => a.seq - b.seq) }
  }

  /** What became of an exchange whose stream closed without a final event. */
  async function settle(state: LiveExchange): Promise<void> {
    const started = state.exchange
    if (!started) throw new Error('The answer stopped before it started.')
    try {
      keep(await api.get('/api/v1/conversations/{conversation_id}/exchanges/{exchange_id}', {
        path: { conversation_id: started.conversation_id, exchange_id: started.exchange_id },
      }))
    } catch {
      keep({ ...started, status: 'interrupted' })
    }
  }

  async function ask(question: string, passage: Passage | null): Promise<void> {
    if (live.value && !live.value.finished) return
    const anchor = { span_ids: passage?.spanIds ?? [], quote: passage?.quote ?? null }
    askError.value = anchorProblem(passage, ANCHOR_LIMITS.askSpans)
    if (askError.value) return
    live.value = startLive(question, anchor)
    controller = new AbortController()
    try {
      const conversation = await ensureConversation(question)
      const stream = api.streamPost('/api/v1/conversations/{conversation_id}/exchanges', {
        path: { conversation_id: conversation.conversation_id },
        body: { question, span_ids: anchor.span_ids, quote: anchor.quote },
        signal: controller.signal,
      })
      for await (const message of stream) {
        const event = parseEvent(message.data)
        if (event && live.value) live.value = applyEvent(live.value, event)
      }
      const end = live.value
      if (end?.exchange && end.finished) keep(end.error ? { ...end.exchange, status: 'failed', error: end.error } : end.exchange)
      else if (end) await settle(end)
      if (end?.error && !end.exchange) askError.value = end.error
      live.value = null
    } catch (cause) {
      const stopped = cause instanceof DOMException && cause.name === 'AbortError'
      const started = live.value?.exchange
      if (started) keep({ ...started, status: stopped ? 'interrupted' : 'failed', error: stopped ? null : problemText(cause) })
      else if (!stopped) askError.value = problemText(cause)
      live.value = null
    } finally {
      controller = null
    }
  }

  function stop(): void {
    controller?.abort()
  }

  useOnReconnect(() => status.value === 'error' && load())
  return { sourceId, runId, info, conversations, current, status, error, live, askError, load, open, startOver, ask, stop }
}

export function useReaderStore(sourceId: string, runId: string | null = null, topic: string | null = null) {
  return defineStore(`reader:${sourceId}:${runId ?? ''}${topic === null ? '' : `:${topic}`}`, () => readerStoreSetup(sourceId, runId, topic))()
}

export type ReaderStore = ReturnType<typeof useReaderStore>
