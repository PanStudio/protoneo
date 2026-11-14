// The reader's own notes on one source. Notes are private and never reach a
// model. Edits and deletions show at once and roll back if the server refuses.
import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { useKernelServices } from '../services'
import { useOnReconnect } from '../stores/connection'
import type { NoteSendBody, SentEvent } from './send'
import type { LoadStatus, Note, Passage } from './types'

export function problemText(cause: unknown): string {
  if (cause instanceof ApiError) return cause.status === 501 ? 'This is not available on this server yet.' : (cause.detail ?? cause.message)
  return cause instanceof Error ? cause.message : String(cause)
}

/** The server's anchor limits (NoteCreate, AskRequest). Past them, a sentence here beats a 422. */
export const ANCHOR_LIMITS = { quote: 4000, noteSpans: 200, askSpans: 50 } as const

export function anchorProblem(passage: Passage | null, maxSpans: number): string | null {
  if (!passage) return null
  if ((passage.quote?.length ?? 0) > ANCHOR_LIMITS.quote) return `The selection is longer than ${ANCHOR_LIMITS.quote} characters. Select a shorter part.`
  if (passage.spanIds.length > maxSpans) return `The selection covers more than ${maxSpans} spans. Select a shorter part.`
  return null
}

export function notesStoreSetup(sourceId: string) {
  const { api } = useKernelServices()
  const path = { id: sourceId }
  const notes = shallowRef<Note[]>([])
  const status = ref<LoadStatus>('idle')
  const error = ref<string | null>(null)

  /** Notes by the first span they anchor to, oldest first: the order they sit in the margin. */
  const bySpan = computed(() => {
    const out = new Map<string, Note[]>()
    for (const note of notes.value) {
      const first = note.anchor.span_ids[0]
      if (!first) continue
      const list = out.get(first) ?? []
      list.push(note)
      out.set(first, list)
    }
    return out
  })

  async function load(): Promise<void> {
    if (status.value === 'loading' || status.value === 'ready') return
    status.value = 'loading'
    error.value = null
    try {
      const all: Note[] = []
      let cursor: string | null | undefined = undefined
      do {
        const page: { items: Note[]; next_cursor?: string | null } = await api.get('/api/v1/sources/{id}/notes', { path, query: { limit: 1000, cursor } })
        all.push(...page.items)
        cursor = page.next_cursor
      } while (cursor)
      notes.value = all.sort((a, b) => a.created_at.localeCompare(b.created_at))
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      status.value = cause.status === 501 ? 'unavailable' : 'error'
      error.value = problemText(cause)
    }
  }

  async function add(passage: Passage, body: string): Promise<Note> {
    const problem = anchorProblem(passage, ANCHOR_LIMITS.noteSpans)
    if (problem) throw new Error(problem)
    const note = await api.post('/api/v1/sources/{id}/notes', { path, body: { span_ids: passage.spanIds, quote: passage.quote, body } })
    notes.value = [...notes.value, note]
    return note
  }

  async function update(noteId: string, body: string): Promise<void> {
    const before = notes.value
    notes.value = before.map((n) => (n.note_id === noteId ? { ...n, body } : n))
    try {
      const saved = await api.patch('/api/v1/sources/{id}/notes/{note_id}', { path: { id: sourceId, note_id: noteId }, body: { body } })
      notes.value = notes.value.map((n) => (n.note_id === noteId ? saved : n))
    } catch (cause) {
      notes.value = before
      throw cause
    }
  }

  async function remove(noteId: string): Promise<void> {
    const before = notes.value
    notes.value = before.filter((n) => n.note_id !== noteId)
    try {
      await api.delete('/api/v1/sources/{id}/notes/{note_id}', { path: { id: sourceId, note_id: noteId } })
    } catch (cause) {
      notes.value = before
      throw cause
    }
  }

  /** A copy of the note becomes an event of the run's chair; the note itself stays private and unchanged. */
  async function send(noteId: string, body: NoteSendBody): Promise<SentEvent> {
    return api.post('/api/v1/sources/{id}/notes/{note_id}/send', { path: { id: sourceId, note_id: noteId }, body })
  }

  useOnReconnect(() => status.value === 'error' && load())
  return { sourceId, notes, bySpan, status, error, load, add, update, remove, send }
}

export function useNotesStore(sourceId: string) {
  return defineStore(`notes:${sourceId}`, () => notesStoreSetup(sourceId))()
}

export type NotesStore = ReturnType<typeof useNotesStore>
