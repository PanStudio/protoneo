// What the Panel tab signs each machine output with (spec 09, the exchange): the
// seat's own summary, where its model ran, what its quotes checked to, and the
// source the run read, all read back from the ledger and the turns.
import type { LedgerEntry, Participant, TurnRow } from '../../../kernel/run/adapters'
import type { Where } from '../../../kernel/ui/PProvenance.vue'

/** Cloud routes are the hosted ones; every other route runs on your own hardware. */
export function whereOf(model: string | null | undefined): Where | null {
  if (!model) return null
  return /^(codex|claude|copilot)\//.test(model) ? 'cloud' : 'local'
}

/** A seat's own account of the source: its first note, else its first claim. */
export function seatSummary(ledger: readonly LedgerEntry[], seatId: string): LedgerEntry | null {
  const own = ledger.filter((e) => e.speaker === seatId && e.valid !== false && e.text)
  return own.find((e) => e.kind === 'note') ?? own.find((e) => e.kind === 'claim') ?? null
}

/** Every quote-check status on what a speaker said, for its grounding line. */
export function quoteStatuses(ledger: readonly LedgerEntry[], speaker: string): (string | null)[] {
  return ledger
    .filter((e) => e.speaker === speaker && e.valid !== false)
    .flatMap((e) => e.citations.filter((c) => c.spanId && c.quote).map((c) => c.status ?? null))
}

/** The synthesizer's latest note, the panel's conclusion. */
export function synthesisNote(ledger: readonly LedgerEntry[]): LedgerEntry | null {
  return [...ledger].reverse().find((e) => e.kind === 'note' && e.tags.includes('synthesis')) ?? null
}

/** The source most quotes point at, so cruxes can find their passages without the job. */
export function sourceOf(ledger: readonly LedgerEntry[]): string | null {
  const n = new Map<string, number>()
  for (const e of ledger) {
    for (const c of e.citations) {
      if (!c.spanId) continue
      const source = c.spanId.replace(/:[^:]*$/, '')
      n.set(source, (n.get(source) ?? 0) + 1)
    }
  }
  return [...n].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null
}

/** Turns and tokens one participant spent, for its provenance line. */
export function spent(turns: readonly TurnRow[], participantId: string): { turns: number; tokens: number } {
  const own = turns.filter((t) => t.participantId === participantId)
  return { turns: own.length, tokens: own.reduce((sum, t) => sum + (Number(t.usage.total_tokens) || 0), 0) }
}

export function participant(participants: readonly Participant[], id: string | null | undefined): Participant | null {
  return participants.find((p) => p.participantId === id) ?? null
}
