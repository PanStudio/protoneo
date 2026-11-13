// Your decision on a run, kept in this browser. The panel proposes an option;
// the server records no human decision yet, so the choice lives here until you
// export the record and file it beside the ADR.
import { ref } from 'vue'

export interface Choice {
  option: string
  at: string
}

const KEY = 'protoneo.decision.choices'

function read(): Record<string, Choice> {
  try {
    const raw: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? '{}')
    if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) return {}
    const out: Record<string, Choice> = {}
    for (const [id, v] of Object.entries(raw as Record<string, unknown>)) {
      const o = v as Partial<Choice> | null
      if (o && typeof o.option === 'string' && o.option) out[id] = { option: o.option, at: typeof o.at === 'string' ? o.at : '' }
    }
    return out
  } catch {
    return {}
  }
}

const choices = ref<Readonly<Record<string, Choice>>>(read())

export function choiceOf(runId: string): Choice | null {
  return choices.value[runId] ?? null
}

/** Records the option you chose for a run; `null` takes it back. */
export function setChoice(runId: string, option: string | null): void {
  const next = { ...choices.value }
  if (option) next[runId] = { option, at: new Date().toISOString() }
  else delete next[runId]
  choices.value = next
  try {
    window.localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    // Storage can be unavailable; the choice still holds for this visit.
  }
}
