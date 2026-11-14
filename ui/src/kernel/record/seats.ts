// Panelists name one another by letters each drew in its own anonymized view,
// so "Panelist A" in the synthesizer's text and in a reviewer's may be two
// different seats. Read in the writer's view, a mention resolves to the seat
// it meant, and the reader sees that seat's name instead of a letter.
import { h, shallowRef, watch, type VNode } from 'vue'
import { useKernelServices } from '../services'
import type { RecordContext } from './context'

export type SeatPart = { t: 'text'; text: string } | { t: 'seat'; pid: string; label: string }

/** The participant a label ("Panelist A") named in a speaker's view, or null. */
export type SeatResolver = (speaker: string, label: string) => string | null

// "Panelist D", "Panelist D's", "Panelists A and B", "Panelists A, D, and E".
// A singular mention takes one letter, so "Panelist A and I" keeps its "I".
const MENTION = /\bPanelist\s+([A-Z])\b|\bPanelists\s+([A-Z]\b(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)[A-Z]\b)*)/g

function push(out: SeatPart[], text: string): void {
  if (!text) return
  const last = out[out.length - 1]
  if (last?.t === 'text') last.text += text
  else out.push({ t: 'text', text })
}

/**
 * Splits text into plain runs and seat mentions. A plural mention resolves
 * only whole: if any of its letters is unknown, it stays as written.
 */
export function seatParts(text: string, resolve: (label: string) => string | null): SeatPart[] {
  const out: SeatPart[] = []
  let at = 0
  for (const m of text.matchAll(MENTION)) {
    const pieces = (m[1] ?? m[2]!).split(/([A-Z])\b/)
    const letters = pieces.filter((_, i) => i % 2 === 1)
    const pids = letters.map((x) => resolve(`Panelist ${x}`))
    if (pids.some((p) => !p)) continue
    push(out, text.slice(at, m.index))
    pieces.forEach((piece, i) => {
      if (i % 2 === 0) push(out, piece)
      else out.push({ t: 'seat', pid: pids[(i - 1) / 2]!, label: `Panelist ${piece}` })
    })
    at = m.index + m[0].length
  }
  push(out, text.slice(at))
  return out
}

// A seat's name is drawn as one box, and a line may break after a box even
// before a comma, so the punctuation or "'s" that follows a name stays on its line.
const TRAIL = /^(?:['’]s\b|[,.;:!?)\]”’])+/

/** Text a speaker wrote, as nodes: its mentions drawn as the seats they name. */
export function seatNodes(text: string, speaker: string | null | undefined, record: RecordContext | null): (VNode | string)[] {
  const seat = record?.seat
  if (!speaker || !seat || !record) return [text]
  const { roster } = record
  const parts = seatParts(text, (label) => seat(speaker, label))
  const out: (VNode | string)[] = []
  let skip = 0
  parts.forEach((p, i) => {
    if (p.t === 'text') {
      if (p.text.length > skip) out.push(p.text.slice(skip))
      skip = 0
      return
    }
    const name = h('b', { class: 'pn-who', style: { '--who': roster.color(p.pid) }, title: `${roster.short(speaker)} wrote “${p.label}”` }, roster.short(p.pid))
    const next = parts[i + 1]
    const glued = next?.t === 'text' ? (TRAIL.exec(next.text)?.[0] ?? '') : ''
    out.push(glued ? h('span', { style: { whiteSpace: 'nowrap' } }, [name, glued]) : name)
    skip = glued.length
  })
  return out
}

type Viewers = Record<string, Record<string, string>>
const loaded = new Map<string, Promise<Viewers>>()

/** Labels a wider read of the run is bringing, so its seats need not ask on their own. */
export function shareLabels(runId: string, viewers: Promise<Viewers>): void {
  if (loaded.has(runId)) return
  loaded.set(runId, viewers)
  viewers.catch(() => loaded.delete(runId))
}

/**
 * Each seat's labels for the others in a run, fetched once per run. Until they
 * arrive, or on a server without them, nothing resolves and letters stay.
 */
export function useSeatResolver(runId: () => string | null | undefined): SeatResolver {
  const { api } = useKernelServices()
  const viewers = shallowRef<Viewers>({})
  watch(
    runId,
    (id) => {
      viewers.value = {}
      if (!id) return
      let task = loaded.get(id)
      if (!task) {
        task = api.get('/api/v1/runs/{id}/labels', { path: { id } }).then((body) => body.viewers)
        loaded.set(id, task)
        task.catch(() => loaded.delete(id))
      }
      task.then(
        (v) => runId() === id && (viewers.value = v),
        () => undefined,
      )
    },
    { immediate: true },
  )
  return (speaker, label) => viewers.value[speaker]?.[label] ?? null
}
