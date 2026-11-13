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

export function notesMarkdown(notes: readonly Note[], ctx: NotesExport): string {
  const index = new Map(ctx.spans.map((s, i) => [s.spanId, i]))
  const headings = ctx.outline
    .flatMap((h) => (index.has(h.span_id) ? [{ at: index.get(h.span_id)!, title: h.title }] : []))
    .sort((a, b) => a.at - b.at)
  const sectionOf = (at: number) => {
    let title = 'Before the first section'
    for (const h of headings) if (h.at <= at) title = h.title
    return title
  }

  const groups = new Map<string, string[]>()
  for (const note of inReadingOrder(notes, index)) {
    const spans = note.anchor.span_ids.flatMap((id) => (index.has(id) ? [ctx.spans[index.get(id)!]!] : [])).sort((a, b) => a.seq - b.seq)
    const section = note.anchor.span_ids.length ? (spans.length ? sectionOf(index.get(spans[0]!.spanId)!) : 'Passages no longer in the source') : `The whole ${ctx.noun}`
    const parts: string[] = []
    if (note.anchor.quote) {
      const checked = note.anchor.quote_status === 'verified' ? '' : ' (these words were not found in the source)'
      parts.push(`${blockquote(note.anchor.quote)}\n>\n> — ${spans.length ? citation(spans) : 'no span'}${checked}`)
    } else if (spans.length) {
      parts.push(`On ${citation(spans)}.`)
    }
    parts.push(note.body.trim())
    const edited = note.updated_at !== note.created_at ? `, edited ${day(note.updated_at)}` : ''
    parts.push(`*Noted ${day(note.created_at)}${edited}.*`)
    const list = groups.get(section) ?? []
    list.push(parts.join('\n\n'))
    groups.set(section, list)
  }

  const count = `${notes.length} ${notes.length === 1 ? 'note' : 'notes'}`
  const head = [
    `# Notes on ${ctx.title}`,
    `${count} on \`${ctx.sourceId}\`, exported ${day(ctx.exportedAt.toISOString())}. Quotes cite the page and the ${ctx.noun}'s span number (s:NNN).`,
  ]
  const body = [...groups].map(([section, items]) => `## ${section}\n\n${items.join('\n\n---\n\n')}`)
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
