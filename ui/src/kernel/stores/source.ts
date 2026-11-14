// Per-source store for the source viewer: the source row, its spans, and the
// Markdown body or LaTeX files when the viewer needs them.
import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import {
  bboxOrigin,
  emptyStructure,
  isPdf,
  toItems,
  toMarkdown,
  toSourceFile,
  toSourceInfo,
  toSpan,
  toStructure,
  viewMode,
  type SourceFile,
  type SourceInfo,
  type SourceStructure,
  type Span,
} from '../source/adapters'
import { warmPdf } from '../source/pdf'
import { useKernelServices } from '../services'
import type { LoadStatus } from './apps'

function sourceStoreSetup(sourceId: string) {
  const { api } = useKernelServices()
  const path = { path: { id: sourceId } }

  const source = shallowRef<SourceInfo | null>(null)
  const spans = shallowRef<Span[]>([])
  const markdown = ref<string | null>(null)
  const files = shallowRef<SourceFile[] | null>(null)
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)
  const structure = shallowRef<SourceStructure>(emptyStructure(sourceId))
  const structureStatus = ref<LoadStatus>('idle')

  const mode = computed(() => viewMode(source.value, spans.value))
  const origin = computed(() => bboxOrigin(source.value))
  const fileUrl = computed(() => api.url('/api/v1/sources/{id}/file', path))
  const bboxCoverage = computed(() =>
    spans.value.length === 0 ? 0 : spans.value.filter((s) => s.locator.bbox !== null).length / spans.value.length,
  )

  async function loadBody(): Promise<void> {
    if (mode.value === 'markdown' && markdown.value === null) {
      markdown.value = await toMarkdown(await api.get('/api/v1/sources/{id}/markdown', path))
    }
    if (mode.value === 'latex' && files.value === null) {
      files.value = toItems(await api.get('/api/v1/sources/{id}/files', path), toSourceFile).items
    }
  }

  /** A caller that knows the source is a PDF before its row comes back starts the bytes now; once loading, the row does. */
  function warmFile(): void {
    if (status.value === 'idle') warmPdf(fileUrl.value)
  }

  async function load(): Promise<void> {
    if (status.value === 'loading' || status.value === 'ready') return
    status.value = 'loading'
    error.value = null
    try {
      // The row comes back long before the spans: a PDF starts on its way now.
      const row = api.get('/api/v1/sources/{id}', path).then((info) => {
        const parsed = toSourceInfo(info)
        if (isPdf(parsed)) warmPdf(fileUrl.value)
        return parsed
      })
      const [info, spanBody] = await Promise.all([row, api.get('/api/v1/sources/{id}/spans', path)])
      source.value = info
      spans.value = toItems(spanBody, toSpan).items.sort((a, b) => a.seq - b.seq)
      await loadBody()
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      error.value = cause
      status.value = 'error'
    }
  }

  /** A source without structure still reads fine, so a failure here stays out of `status`. */
  async function loadStructure(): Promise<void> {
    if (structureStatus.value === 'loading' || structureStatus.value === 'ready') return
    structureStatus.value = 'loading'
    try {
      structure.value = toStructure(sourceId, await api.get('/api/v1/sources/{id}/structure', path))
      structureStatus.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      structureStatus.value = 'error'
    }
  }

  function figureUrl(spanId: string): string {
    return api.url('/api/v1/sources/{id}/figures/{span_id}/image', { path: { id: sourceId, span_id: spanId } })
  }

  return {
    sourceId, source, spans, markdown, files, status, error, mode, origin, fileUrl, bboxCoverage,
    structure, structureStatus, load, loadStructure, warmFile, figureUrl,
  }
}

export function useSourceStore(sourceId: string) {
  return defineStore(`source:${sourceId}`, () => sourceStoreSetup(sourceId))()
}

export type SourceStore = ReturnType<typeof useSourceStore>
