// The machine-written text estimate for one parsed source: how likely its prose
// came from a language model, from what the text itself states and from
// patterns that recur across the whole text. Computed at parse, read once here.
// A hint for the human reader; nothing the panel writes reads it.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { useKernelServices } from '../services'
import { useOnReconnect } from '../stores/connection'
import type { SpanMark } from '../source/layers'
import { problemText } from './notes'
import type { AiTextPassage, AiTextReport, LoadStatus } from './types'

export const AI_TEXT_LAYER = 'ai-text'

export const BAND_LABEL: Record<AiTextReport['band'], string> = {
  ai_stated: 'The text states machine help',
  ai_typical: 'Reads like machine-written text',
  mixed: 'Mixed signals',
  human_typical: 'Reads like human-written text',
}

/** Passages dense in model-typical patterns, as tinted spans for the page. */
export function aiTextMarks(passages: readonly AiTextPassage[]): SpanMark[] {
  return passages.map((p) => ({
    id: `ai-text:${p.span_id}`,
    spanId: p.span_id,
    layer: AI_TEXT_LAYER,
    shape: 'square' as const,
    color: 'var(--pn-warn)',
    tint: 'warn' as const,
    label: `Machine-typical patterns: ${p.markers.slice(0, 4).join(', ')}`,
  }))
}

export function aiTextStoreSetup(sourceId: string) {
  const { api } = useKernelServices()
  const report = shallowRef<AiTextReport | null>(null)
  const status = ref<LoadStatus>('idle')
  const error = ref<string | null>(null)

  let pending: Promise<AiTextReport | null> | null = null

  async function fetch(): Promise<AiTextReport | null> {
    status.value = 'loading'
    try {
      report.value = await api.get('/api/v1/sources/{id}/ai-text', { path: { id: sourceId } })
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      status.value = cause.status === 404 || cause.status === 409 || cause.status === 501 ? 'unavailable' : 'error'
      error.value = problemText(cause)
    } finally {
      pending = null
    }
    return report.value
  }

  /** Reads the estimate once; callers during the read share it. */
  function load(): Promise<AiTextReport | null> {
    if (status.value === 'ready') return Promise.resolve(report.value)
    return (pending ??= fetch())
  }

  useOnReconnect(() => status.value === 'error' && load())
  return { sourceId, report, status, error, load }
}

export function useAiTextStore(sourceId: string) {
  return defineStore(`ai-text:${sourceId}`, () => aiTextStoreSetup(sourceId))()
}

export type AiTextStore = ReturnType<typeof useAiTextStore>
