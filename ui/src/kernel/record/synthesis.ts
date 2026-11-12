// The synthesizer's structured note (ext.synthesis): what the panel agrees on,
// where it still splits, and the plan it proposes, each item tied to events.

export interface SynthesisItem {
  text: string
  events: string[]
  /** A split's status ('unresolved', 'resolved'), or a plan item's priority. */
  tag: string | null
}

export interface Synthesis {
  agreements: SynthesisItem[]
  splits: SynthesisItem[]
  plan: SynthesisItem[]
}

function items(raw: unknown, textKey: string, tagKey: string): SynthesisItem[] {
  if (!Array.isArray(raw)) return []
  return raw.flatMap((x): SynthesisItem[] => {
    if (!x || typeof x !== 'object') return []
    const r = x as Record<string, unknown>
    const text = typeof r[textKey] === 'string' ? (r[textKey] as string).trim() : ''
    if (!text) return []
    const events = Array.isArray(r.events) ? r.events.map(String) : []
    return [{ text, events, tag: typeof r[tagKey] === 'string' ? (r[tagKey] as string) : null }]
  })
}

export function readSynthesis(ext: Record<string, unknown> | null | undefined): Synthesis | null {
  const raw = ext?.synthesis
  if (!raw || typeof raw !== 'object') return null
  const s = raw as Record<string, unknown>
  const out = { agreements: items(s.agreements, 'text', 'status'), splits: items(s.cruxes, 'text', 'status'), plan: items(s.revision_plan, 'action', 'priority') }
  return out.agreements.length || out.splits.length || out.plan.length ? out : null
}

/** A chip label for a list of events: "e3", or "e3 +2". */
export function refLabel(events: readonly string[]): string {
  return events.length > 1 ? `${events[0]} +${events.length - 1}` : (events[0] ?? '')
}
