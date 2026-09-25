// Layout for the argument map: one lane per speaker, events ordered by
// ledger sequence along the lane, and links from each event to the events it
// targets. Pure and deterministic, so the same record always draws the same.
import type { LedgerEntry } from '../run/adapters'

export interface MapNode {
  entry: LedgerEntry
  x: number
  y: number
  lane: number
}

export interface MapLink {
  from: MapNode
  to: MapNode
  kind: string
}

export interface ArgumentMap {
  lanes: string[]
  nodes: MapNode[]
  links: MapLink[]
  width: number
  height: number
}

export const LANE_H = 56
export const STEP_W = 26
export const LEFT = 120

export function argumentMap(
  entries: readonly LedgerEntry[],
  laneOrder: readonly string[],
  keep: (e: LedgerEntry) => boolean = () => true,
  step: number = STEP_W,
): ArgumentMap {
  const shown = entries.filter(keep).sort((a, b) => a.seq - b.seq)
  const speakers = new Set(shown.map((e) => e.speaker))
  const lanes = [...laneOrder.filter((s) => speakers.has(s)), ...[...speakers].filter((s) => !laneOrder.includes(s)).sort()]
  const laneOf = new Map(lanes.map((s, i) => [s, i]))
  const nodes = shown.map((entry, i) => {
    const lane = laneOf.get(entry.speaker) ?? 0
    return { entry, lane, x: LEFT + 16 + i * step, y: lane * LANE_H + LANE_H / 2 }
  })
  const byId = new Map(nodes.map((n) => [n.entry.eventId, n]))
  const links: MapLink[] = []
  for (const n of nodes)
    for (const t of n.entry.targets) {
      const to = byId.get(t)
      if (to) links.push({ from: n, to, kind: n.entry.kind })
    }
  return { lanes, nodes, links, width: LEFT + 32 + nodes.length * step, height: Math.max(1, lanes.length) * LANE_H }
}

/** Curved link path between two nodes; same-lane links bow upward. */
export function linkPath(l: MapLink): string {
  const { from: a, to: b } = l
  if (a.lane === b.lane) {
    const mid = (a.x + b.x) / 2
    return `M${a.x} ${a.y} Q ${mid} ${a.y - LANE_H * 0.55} ${b.x} ${b.y}`
  }
  const dx = Math.max(24, Math.abs(a.x - b.x) / 2)
  return `M${a.x} ${a.y} C ${a.x - dx} ${a.y}, ${b.x + dx} ${b.y}, ${b.x} ${b.y}`
}
