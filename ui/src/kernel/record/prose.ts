// A small, safe reader for writer prose: paragraphs, bullet and numbered
// lists, headings, bold, italic, code, and ledger event references. It
// produces a token tree that components render as text nodes, so model
// output never reaches innerHTML.
import { EVENT_REF, expandRange, SPAN_REF } from './context'

export type Inline =
  | { t: 'text'; text: string }
  | { t: 'b' | 'i' | 'code'; text: string }
  | { t: 'ref'; ids: string[]; label: string }
  | { t: 'span'; seq: number; label: string }

export type Block =
  | { type: 'p'; inline: Inline[] }
  | { type: 'h'; level: number; inline: Inline[] }
  | { type: 'ul'; items: Inline[][] }
  | { type: 'ol'; start: number; items: Inline[][] }

const STYLED = /(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)/g
// The writer wraps its references in brackets, "[e5, e23]" or "(s:12)". A chip
// is its own bracket, so a group holding nothing but references loses them.
const REF = String.raw`(?:e\d+(?:\s*[–-]\s*e\d+)?|s:\d{1,6}(?:\s*[–-]\s*(?:s:)?\d{1,6})?)`
const REF_SEP = String.raw`\s*(?:,|;|\band\b|\bvs\.?)\s*`
const REF_GROUP = new RegExp(String.raw`\[\s*(${REF}(?:${REF_SEP}${REF})*)\s*\]|\(\s*(${REF}(?:${REF_SEP}${REF})*)\s*\)`, 'g')

function spans(text: string): Inline[] {
  const out: Inline[] = []
  let last = 0
  for (const m of text.matchAll(SPAN_REF)) {
    const at = m.index ?? 0
    if (at > last) out.push(...events(text.slice(last, at)))
    out.push({ t: 'span', seq: Number(m[1]), label: m[0] })
    last = at + m[0].length
  }
  if (last < text.length) out.push(...events(text.slice(last)))
  return out
}

function events(text: string): Inline[] {
  const out: Inline[] = []
  let last = 0
  for (const m of text.matchAll(EVENT_REF)) {
    const at = m.index ?? 0
    if (at > last) out.push({ t: 'text', text: text.slice(last, at) })
    out.push({ t: 'ref', ids: expandRange(Number(m[1]), m[2] ? Number(m[2]) : null), label: m[0] })
    last = at + m[0].length
  }
  if (last < text.length) out.push({ t: 'text', text: text.slice(last) })
  return out
}

export function inline(text: string): Inline[] {
  const out: Inline[] = []
  const bare = text.replace(REF_GROUP, (_, square?: string, round?: string) => square ?? round ?? '')
  for (const part of bare.split(STYLED)) {
    if (!part) continue
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) out.push({ t: 'b', text: part.slice(2, -2) })
    else if (part.startsWith('`') && part.endsWith('`') && part.length > 2) out.push({ t: 'code', text: part.slice(1, -1) })
    else if (part.startsWith('*') && part.endsWith('*') && part.length > 2) out.push({ t: 'i', text: part.slice(1, -1) })
    else out.push(...spans(part))
  }
  return out
}

const BULLET = /^\s*[-*•]\s+/
const NUMBERED = /^\s*(\d+)[.)]\s+/

export function parseProse(md: string): Block[] {
  const blocks: Block[] = []
  const lines = md.replace(/\r\n/g, '\n').split('\n')
  let para: string[] = []
  const flush = () => {
    if (para.length) blocks.push({ type: 'p', inline: inline(para.join(' ')) })
    para = []
  }
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]!
    if (!line.trim()) {
      flush()
      continue
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(line)
    if (h) {
      flush()
      blocks.push({ type: 'h', level: h[1]!.length, inline: inline(h[2]!) })
      continue
    }
    const kind = BULLET.test(line) ? 'ul' : NUMBERED.test(line) ? 'ol' : null
    if (kind) {
      flush()
      const marker = kind === 'ul' ? BULLET : NUMBERED
      const items: Inline[][] = []
      while (i < lines.length && marker.test(lines[i]!)) {
        items.push(inline(lines[i]!.replace(marker, '')))
        let next = i + 1
        while (next < lines.length && !lines[next]!.trim()) next++
        if (next >= lines.length || !marker.test(lines[next]!)) break
        i = next
      }
      if (kind === 'ol') blocks.push({ type: 'ol', start: Number(NUMBERED.exec(line)![1]), items })
      else blocks.push({ type: 'ul', items })
      continue
    }
    para.push(line.trim())
  }
  flush()
  return blocks
}
