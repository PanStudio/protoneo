// The reader's notes as Markdown to keep: grouped under the section each sits
// in, with the quoted words cited to page and span (s:NNN), then the note.
import type { HeadingEntry, Span } from '../source/adapters'
import { inReadingOrder } from './room'
import type { Note } from './types'

export interface NotesExport {
  title: string
  sourceId: string
  /** What the document is called here: "source", "paper". */
  noun: string
  spans: readonly Span[]
  outline: readonly HeadingEntry[]
  exportedAt: Date
}

const label = (span: Span) => `s:${String(span.seq).padStart(3, '0')}`
const day = (iso: string) => iso.slice(0, 10)

function blockquote(text: string): string {
  return text.split(/\r?\n/).map((line) => (line.trim() ? `> ${line}` : '>')).join('\n')
}

/** Where a note's spans are: "p. 3, s:042" or "pp. 3–4, s:042 to s:051". */
function citation(spans: readonly Span[]): string {
  const first = spans[0]!
  const last = spans.at(-1)!
  const p1 = first.locator.page
  const p2 = last.locator.page
  const pages = p1 == null ? '' : p2 != null && p2 !== p1 ? `pp. ${p1}–${p2}, ` : `p. ${p1}, `
  return pages + (first === last ? label(first) : `${label(first)} to ${label(last)}`)
}

export interface NotesItem {
  /** The words the note is on, as the reader took them. */
  quote: string | null
  /** Where those words are: "p. 3, s:042"; null when the passage is gone. */
  cite: string | null
  /** The quote was not found in the source. */
  unchecked: boolean
  body: string
  noted: string
  edited: string | null
}

export interface NotesSection {
  title: string
  /** 1 for a top section, 2 for one under it, and so on. */
  level: number
  /** Empty for a section shown only to place the ones under it. */
  items: NotesItem[]
}

export interface NotesDocument {
  title: string
  count: string
  sections: NotesSection[]
}

export interface Heading {
  title: string
  spanId: string
}

export interface NotesGroup {
  title: string
  /** The heading the title is taken from; null when the group is named here, not by the source. */
  spanId: string | null
  /** The headings it sits under, outermost first. */
  within: Heading[]
  notes: Note[]
}

/** For each group, the headings it sits under that the groups before it have not opened: shown first, to place it. */
export function opening(groups: readonly Pick<NotesGroup, 'spanId' | 'within'>[]): Heading[][] {
  let open: string[] = []
  return groups.map(({ spanId, within }) => {
    let k = 0
    while (k < within.length && open[k] === within[k]!.spanId) k++
    open = spanId ? [...within.map((h) => h.spanId), spanId] : []
    return within.slice(k)
  })
}

/** Notes in reading order under the section each sits in: notes on the whole source first, lost passages last. */
export function notesBySection(notes: readonly Note[], spans: readonly Span[], outline: readonly HeadingEntry[], noun: string): NotesGroup[] {
  const index = new Map(spans.map((s, i) => [s.spanId, i]))
  // The top sections are at the shallowest depth with three headings, as the rail has them,
  // so a paper's title above its sections does not hold them all.
  const depths = [...new Set(outline.map((h) => h.depth))].sort((a, b) => a - b)
  const top = depths.find((d) => outline.filter((h) => h.depth === d).length >= 3) ?? depths[0] ?? 0
  const headings = outline
    .flatMap((h) => (index.has(h.span_id) ? [{ at: index.get(h.span_id)!, title: h.title, spanId: h.span_id, depth: h.depth, within: [] as Heading[] }] : []))
    .sort((a, b) => a.at - b.at)
  const stack: typeof headings = []
  for (const h of headings) {
    while (stack.length && stack.at(-1)!.depth >= h.depth) stack.pop()
    h.within = stack.map(({ title, spanId }) => ({ title, spanId }))
    if (h.depth >= top) stack.push(h)
  }
  const sectionOf = (at: number) => {
    let found: Omit<NotesGroup, 'notes'> = { title: 'Before the first section', spanId: null, within: [] }
    for (const h of headings) if (h.at <= at) found = h
    return found
  }
  const groups = new Map<string, NotesGroup>()
  for (const note of inReadingOrder(notes, index)) {
    const at = note.anchor.span_ids.flatMap((id) => (index.has(id) ? [index.get(id)!] : []))
    const { title, spanId, within } = !note.anchor.span_ids.length
      ? { title: `The whole ${noun}`, spanId: null, within: [] }
      : at.length
        ? sectionOf(Math.min(...at))
        : { title: 'Passages no longer in the source', spanId: null, within: [] }
    const key = spanId ?? title
    const group = groups.get(key) ?? groups.set(key, { title, spanId, within, notes: [] }).get(key)!
    group.notes.push(note)
  }
  return [...groups.values()]
}

/** The notes as one document, grouped under the section each sits in, in reading order. */
export function notesDocument(notes: readonly Note[], ctx: NotesExport): NotesDocument {
  const index = new Map(ctx.spans.map((s, i) => [s.spanId, i]))
  const item = (note: Note): NotesItem => {
    const spans = note.anchor.span_ids.flatMap((id) => (index.has(id) ? [ctx.spans[index.get(id)!]!] : [])).sort((a, b) => a.seq - b.seq)
    return {
      quote: note.anchor.quote || null,
      cite: spans.length ? citation(spans) : null,
      unchecked: !!note.anchor.quote && note.anchor.quote_status !== 'verified',
      body: note.body.trim(),
      noted: day(note.created_at),
      edited: note.updated_at !== note.created_at ? day(note.updated_at) : null,
    }
  }
  const groups = notesBySection(notes, ctx.spans, ctx.outline, ctx.noun)
  const opens = opening(groups)
  const sections = groups.flatMap(({ title, within, notes }, i): NotesSection[] => {
    const above = opens[i]!
    const from = within.length - above.length + 1
    return [...above.map((h, j) => ({ title: h.title, level: from + j, items: [] })), { title, level: within.length + 1, items: notes.map(item) }]
  })
  const count = `${notes.length} ${notes.length === 1 ? 'note' : 'notes'}`
  return { title: ctx.title, count, sections }
}

export function notesMarkdown(notes: readonly Note[], ctx: NotesExport): string {
  const doc = notesDocument(notes, ctx)
  const head = [
    `# Notes on ${doc.title}`,
    `${doc.count} on \`${ctx.sourceId}\`, exported ${day(ctx.exportedAt.toISOString())}. Quotes cite the page and the ${ctx.noun}'s span number (s:NNN).`,
  ]
  const body = doc.sections.map(({ title, level, items }) => {
    const text = items.map((item) => {
      const parts: string[] = []
      if (item.quote) parts.push(`${blockquote(item.quote)}\n>\n> — ${item.cite ?? 'no span'}${item.unchecked ? ' (these words were not found in the source)' : ''}`)
      else if (item.cite) parts.push(`On ${item.cite}.`)
      parts.push(item.body)
      parts.push(`*Noted ${item.noted}${item.edited ? `, edited ${item.edited}` : ''}.*`)
      return parts.join('\n\n')
    })
    const heading = `${'#'.repeat(Math.min(level + 1, 6))} ${title}`
    return items.length ? `${heading}\n\n${text.join('\n\n---\n\n')}` : heading
  })
  return `${[...head, ...body].join('\n\n')}\n`
}

export function exportName(title: string, sourceId: string): string {
  const slug = title.toLowerCase().normalize('NFKD').replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-+|-+$/g, '').slice(0, 60).replace(/-+$/, '')
  return `notes-${slug || sourceId}.md`
}

/** Saves text as a file through the browser's download. */
export function download(name: string, text: string, type = 'text/markdown;charset=utf-8'): void {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
