// The AI-text hint for one parsed source, read once here. It carries two things
// apart: the style-pattern signal (how strongly style patterns common in model
// output recur across the text, not a probability that a model wrote it) and the
// assistance the text itself declares. Computed at parse. A hint for the human
// reader; nothing the panel writes reads it.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { useKernelServices } from '../services'
import { useOnReconnect } from '../stores/connection'
import type { SpanMark } from '../source/layers'
import { problemText } from './notes'
import type { AiTextPassage, AiTextReport, LoadStatus } from './types'

export const AI_TEXT_LAYER = 'ai-text'

// `ai_stated` only comes from a report stored before declarations were split
// from the style signal; the server recomputes those on read.
export const BAND_LABEL: Record<AiTextReport['band'], string> = {
  ai_stated: 'Declared AI assistance',
  ai_typical: 'Strong style-pattern signal',
  mixed: 'Mixed style patterns',
  human_typical: 'Few style patterns',
}

const SCOPE_WORDS: Record<string, string> = { text: 'the text', code: 'code', method: 'the method' }

/** The assistance the text declares, as one line; never part of the style signal. */
export function declaredLine(d: AiTextReport['disclosure'], noun = 'text'): string {
  if (d.disclosed) {
    const what = d.scopes.map((s) => SCOPE_WORDS[s] ?? s).join(', ') || 'an unspecified purpose'
    return `Declared AI assistance with ${what}${d.vendors.length ? ` (${d.vendors.join(', ')})` : ''}`
  }
  return d.denied ? `The ${noun} states no AI use` : 'No AI-use statement found'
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
    label: `Style patterns: ${p.markers.slice(0, 4).join(', ')}`,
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

  /** Reads the hint once; callers during the read share it. */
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
