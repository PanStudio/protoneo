// The sources list in people words: where the reader stands with each paper
// (unread, reading, read) or why it cannot be read yet, the facts of the paper
// on one line, and the tally of those states that doubles as the filter.
import type { StatusTone } from '../ui/status'
import type { SourceProgress } from '../reading/progress'
import type { SourceInfo } from './adapters'

export type ReadState = 'unread' | 'reading' | 'read' | 'parsing' | 'failed'

export interface ReadStateInfo {
  id: ReadState
  label: string
  tone: StatusTone
  /** Shown in the tally only when it has sources or is the filter in use. */
  quiet?: boolean
}

export const READ_STATES: readonly ReadStateInfo[] = [
  { id: 'reading', label: 'Reading', tone: 'you' },
  { id: 'unread', label: 'Not opened', tone: 'muted' },
  { id: 'read', label: 'Read through', tone: 'ok' },
  { id: 'parsing', label: 'Being parsed', tone: 'live', quiet: true },
  { id: 'failed', label: 'Could not parse', tone: 'bad', quiet: true },
]

export function readStateOf(source: Pick<SourceInfo, 'status'>, progress: SourceProgress | null): ReadState {
  if (source.status === 'failed') return 'failed'
  if (source.status !== 'ready') return 'parsing'
  if (!progress || progress.read.size === 0) return 'unread'
  return progress.share >= 1 ? 'read' : 'reading'
}

/** The button at the row's right edge, by where the reader stands. */
export const READ_VERB: Record<ReadState, string | null> = {
  unread: 'Start reading',
  reading: 'Continue reading',
  read: 'Open',
  parsing: null,
  failed: null,
}

const KIND: Record<string, string> = { pdf: 'PDF', markdown: 'Markdown', text: 'Text', latex: 'LaTeX' }
const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) && v > 0 ? v : null)
const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`

export function kindOf(source: Pick<SourceInfo, 'kind' | 'mime'>): string {
  if (source.mime === 'application/pdf') return 'PDF'
  if (source.mime === 'text/markdown') return 'Markdown'
  if (source.mime === 'text/plain') return 'Text'
  return KIND[source.kind] ?? 'Document'
}

/** Pages in the paper, when the parser counted them. */
export function pagesOf(source: Pick<SourceInfo, 'meta'>): number | null {
  return num(source.meta.page_count)
}

/** The paper's facts on one line: kind, length, what it holds. */
export function factsOf(source: Pick<SourceInfo, 'kind' | 'mime' | 'meta'>): string[] {
  const out = [kindOf(source)]
  const pages = pagesOf(source)
  if (pages) out.push(count(pages, 'page'))
  // About six characters a word, rounded so it reads as an estimate.
  const chars = num(source.meta.char_count)
  if (chars && chars >= 600) out.push(`about ${count(Math.round(chars / 6 / 100) * 100, 'word')}`)
  const kinds = source.meta.kinds && typeof source.meta.kinds === 'object' ? (source.meta.kinds as Record<string, unknown>) : {}
  const figures = num(kinds.figure)
  const tables = num(kinds.table)
  if (figures) out.push(count(figures, 'figure'))
  if (tables) out.push(count(tables, 'table'))
  return out
}

export function countStates(states: readonly ReadState[]): Record<ReadState, number> {
  const out: Record<ReadState, number> = { unread: 0, reading: 0, read: 0, parsing: 0, failed: 0 }
  for (const s of states) out[s]++
  return out
}
