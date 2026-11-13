// Your word on each edit the writer proposed, kept in this browser. The server
// records no verdict yet: the writer edits the workspace file in place, so
// keeping an edit marks it reviewed and setting it aside does not undo it.
import { ref } from 'vue'

export type Verdict = 'kept' | 'set_aside'

export interface TurnVerdict {
  verdict: Verdict
  at: string
}

const KEY = 'protoneo.write.verdicts'

function read(): Record<string, TurnVerdict> {
  try {
    const raw: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? '{}')
    if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) return {}
    const out: Record<string, TurnVerdict> = {}
    for (const [id, v] of Object.entries(raw as Record<string, unknown>)) {
      const o = v as Partial<TurnVerdict> | null
      if (o && (o.verdict === 'kept' || o.verdict === 'set_aside')) out[id] = { verdict: o.verdict, at: typeof o.at === 'string' ? o.at : '' }
    }
    return out
  } catch {
    return {}
  }
}

const verdicts = ref<Readonly<Record<string, TurnVerdict>>>(read())

export function verdictOf(turnId: string): TurnVerdict | null {
  return verdicts.value[turnId] ?? null
}

/** Records your verdict on a turn; `null` takes it back. */
export function setVerdict(turnId: string, verdict: Verdict | null): void {
  const next = { ...verdicts.value }
  if (verdict) next[turnId] = { verdict, at: new Date().toISOString() }
  else delete next[turnId]
  verdicts.value = next
  try {
    window.localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    // Storage can be unavailable; the verdict still holds for this visit.
  }
}
