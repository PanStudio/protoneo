// Narrow shapes for source resources and the one place that maps server
// bodies onto them. The generated OpenAPI types are approximate until the
// server publishes its schema, so bodies pass through here as `unknown`.

import type { components } from '../api/schema'

export type SourceStatus = 'pending' | 'parsing' | 'ready' | 'failed' | (string & {})

export interface SourceInfo {
  sourceId: string
  status: SourceStatus
  title: string
  mime: string
  kind: string
  parser: string
  error: string | null
  createdAt: string | null
  meta: Record<string, unknown>
}

export interface Locator {
  page: number | null
  /** [x0, y0, x1, y1] in PDF points. */
  bbox: [number, number, number, number] | null
  charStart: number | null
  charEnd: number | null
  file: string | null
  lineStart: number | null
  lineEnd: number | null
  sectionPath: string[]
}

export interface Span {
  spanId: string
  seq: number
  kind: string
  text: string
  locator: Locator
}

export interface SourceFile {
  path: string
  text: string
}

/** A citation pointing into a source, supplied by the embedding view. */
export interface Anchor {
  id: string
  span_id: string
  quote: string
  label: string
  status: string
}

export type SourceStructure = components['schemas']['SourceStructure']
export type HeadingEntry = components['schemas']['HeadingEntry']
export type ObjectEntry = components['schemas']['ObjectEntry']
export type ReferenceEntry = components['schemas']['ReferenceEntry']

type Json = Record<string, unknown>

function obj(value: unknown): Json {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Json) : {}
}

function str(value: unknown, fallback = ''): string {
  return typeof value === 'string' ? value : fallback
}

function num(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

export function toSourceInfo(body: unknown): SourceInfo {
  const o = obj(body)
  return {
    sourceId: str(o.source_id) || str(o.id),
    status: str(o.status, 'pending'),
    title: str(o.title) || str(o.filename) || str(o.source_id) || str(o.id),
    mime: str(o.mime) || str(o.media_type),
    kind: str(o.kind),
    parser: str(o.parser),
    error: typeof o.error === 'string' && o.error ? o.error : null,
    createdAt: typeof o.created_at === 'string' ? o.created_at : null,
    meta: obj(o.meta),
  }
}

export function toLocator(raw: unknown): Locator {
  const o = obj(raw)
  const box = Array.isArray(o.bbox) && o.bbox.length === 4 && o.bbox.every((v) => typeof v === 'number') ? o.bbox : null
  return {
    page: num(o.page),
    bbox: box as Locator['bbox'],
    charStart: num(o.char_start),
    charEnd: num(o.char_end),
    file: typeof o.file === 'string' ? o.file : null,
    lineStart: num(o.line_start),
    lineEnd: num(o.line_end),
    sectionPath: Array.isArray(o.section_path) ? o.section_path.map(String) : [],
  }
}

export function toSpan(raw: unknown): Span {
  const o = obj(raw)
  return {
    spanId: str(o.span_id) || str(o.id),
    seq: num(o.seq) ?? 0,
    kind: str(o.kind, 'paragraph'),
    text: str(o.text),
    locator: toLocator(o.locator),
  }
}

export function toItems<T>(body: unknown, item: (raw: unknown) => T): { items: T[]; nextCursor: string | null } {
  const o = obj(body)
  const list = Array.isArray(body) ? body : Array.isArray(o.items) ? o.items : []
  return { items: list.map(item), nextCursor: typeof o.next_cursor === 'string' ? o.next_cursor : null }
}

export function toSourceFile(raw: unknown): SourceFile {
  const o = obj(raw)
  return { path: str(o.path), text: str(o.text) }
}

export function emptyStructure(sourceId: string): SourceStructure {
  return { source_id: sourceId, outline: [], objects: [], references: [], dangling_markers: [] }
}

/** Keeps the lists the surface walks safe to walk, whatever the server sent. */
export function toStructure(sourceId: string, body: unknown): SourceStructure {
  const o = obj(body) as Partial<SourceStructure>
  return {
    source_id: sourceId,
    outline: Array.isArray(o.outline) ? o.outline : [],
    objects: Array.isArray(o.objects) ? o.objects : [],
    references: Array.isArray(o.references) ? o.references : [],
    dangling_markers: Array.isArray(o.dangling_markers) ? o.dangling_markers : [],
  }
}

/** The Markdown body may come back as text (a Blob) or as JSON. */
export async function toMarkdown(body: unknown): Promise<string> {
  if (typeof body === 'string') return body
  if (typeof Blob !== 'undefined' && body instanceof Blob) return body.text()
  const o = obj(body)
  return str(o.markdown) || str(o.text)
}

/** Origin of bbox y coordinates. Docling spans are converted to top-left. */
export function bboxOrigin(source: SourceInfo | null): 'top_left' | 'bottom_left' {
  return source?.meta.bbox_origin === 'bottom_left' ? 'bottom_left' : 'top_left'
}

export type ViewMode = 'pdf' | 'latex' | 'markdown'

/** The source's row says it is a PDF, before any span confirms it can be drawn as one. */
export function isPdf(source: SourceInfo | null): boolean {
  return source?.mime === 'application/pdf' || !!source?.title.toLowerCase().endsWith('.pdf')
}

/** Picks the renderer from what the spans can locate. */
export function viewMode(source: SourceInfo | null, spans: readonly Span[]): ViewMode {
  if (spans.some((s) => s.locator.file !== null)) return 'latex'
  if (isPdf(source) && spans.some((s) => s.locator.bbox !== null && s.locator.page !== null)) return 'pdf'
  return 'markdown'
}
