// Tool calls in a turn transcript. A turn in retrieval mode sees only the
// source outline and reads the source through `source.search` and
// `source.read`; the transcript records each call with its arguments, the
// text the model got back and the span ids that text came from. This reads
// those entries into something the turn detail can show compactly.

export interface ToolSpanLine {
  /** The marker the model saw, such as "s:33" or "s2:12". */
  marker: string
  /** The full span id behind the marker, when the result names it. */
  spanId: string | null
  text: string
}

export interface ToolCallView {
  attempt: number
  /** Canonical dotted name: "source.search", "source.read". */
  name: string
  args: Record<string, unknown>
  /** Plain-words description of the request, such as `"latency" (8 spans)`. */
  request: string
  /** First line of a result that is not a span, such as "4 spans match". */
  headline: string
  lines: ToolSpanLine[]
  spans: string[]
  failed: boolean
}

type Json = Record<string, unknown>

function obj(value: unknown): Json {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Json) : {}
}

const TOOL_PREFIXES = ['source', 'ledger', 'web']
const MARKER_LINE = /^⟦(s\d*:\d+)⟧ ?(.*)$/

/** Wire names use an underscore ("source_read"); show the canonical name. */
export function canonicalToolName(name: string): string {
  if (name.includes('.')) return name
  const i = name.indexOf('_')
  return i > 0 && TOOL_PREFIXES.includes(name.slice(0, i)) ? `${name.slice(0, i)}.${name.slice(i + 1)}` : name
}

function describeRequest(name: string, args: Json): string {
  if (name === 'source.search') {
    const k = typeof args.k === 'number' ? ` (up to ${args.k})` : ''
    return `"${String(args.query ?? '')}"${k}`
  }
  if (name === 'source.read') {
    if (Array.isArray(args.spans)) return args.spans.map(String).join(', ')
    const from = args.from_seq
    const to = args.to_seq ?? from
    const src = typeof args.source === 'number' ? ` of source ${args.source}` : ''
    return `s:${String(from)} to s:${String(to)}${src}`
  }
  return JSON.stringify(args)
}

function seqOf(marker: string): number {
  return Number(marker.slice(marker.indexOf(':') + 1))
}

/** The span id behind each marker: results list spans in the order they print them. */
function linkSpans(lines: { marker: string; text: string }[], spans: string[]): ToolSpanLine[] {
  const aligned = lines.length === spans.length && lines.every((l, i) => Number(spans[i]!.split(':').pop()) === seqOf(l.marker))
  return lines.map((l, i) => ({
    ...l,
    spanId: aligned ? spans[i]! : (spans.find((id) => Number(id.split(':').pop()) === seqOf(l.marker)) ?? null),
  }))
}

function toToolCall(entry: Json): ToolCallView {
  const name = canonicalToolName(String(entry.name ?? ''))
  const args = obj(entry.arguments)
  const content = typeof entry.content === 'string' ? entry.content : ''
  const spans = Array.isArray(entry.spans) ? entry.spans.map(String) : []
  const lines: { marker: string; text: string }[] = []
  let headline = ''
  for (const raw of content.split('\n')) {
    const line = raw.trim()
    if (!line) continue
    const m = MARKER_LINE.exec(line)
    if (m) lines.push({ marker: m[1]!, text: m[2]! })
    else if (lines.length) lines[lines.length - 1]!.text += ` ${line}`
    else if (!headline) headline = line
  }
  return {
    attempt: typeof entry.attempt === 'number' ? entry.attempt : 1,
    name,
    args,
    request: describeRequest(name, args),
    headline,
    lines: linkSpans(lines, spans),
    spans,
    failed: entry.error === true || typeof entry.error === 'string',
  }
}

/** Every tool call in a turn transcript, in the order the model made them. */
export function toolCalls(transcript: unknown): ToolCallView[] {
  if (!Array.isArray(transcript)) return []
  return transcript.map(obj).filter((e) => e.type === 'tool_call').map(toToolCall)
}
