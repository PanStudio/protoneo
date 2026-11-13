// The Record tab's trail: what a machine stage says about itself in one pencil
// line, the model and where it ran when there is one, else the counts.
import { modelWhere } from '../../../kernel/run/display'
import { formatDuration, formatTokens } from '../../../kernel/ui/status'
import type { Band } from './record'

const PLACE_WORDS = { local: 'this machine', network: 'the local network', cloud: 'cloud' } as const

/** The places a stage's models ran, said in one phrase: "this machine and cloud". */
function placesSaid(places: Set<ReturnType<typeof modelWhere>>): string {
  const words = (['local', 'network', 'cloud'] as const).filter((p) => places.has(p)).map((p) => PLACE_WORDS[p])
  return words.length > 1 ? `${words.slice(0, -1).join(', ')} and ${words.at(-1)}` : (words[0] ?? '')
}

/** A machine stage's signature: one model and where it ran when that is all, else the count. */
export function signature(b: Band): { model: string | null; where: ReturnType<typeof modelWhere>; cost: string } {
  const places = new Set(b.models.map((m) => modelWhere(m.name)))
  const n = b.models.reduce((sum, m) => sum + m.turns, 0)
  const cost = [
    `${n} ${n === 1 ? 'turn' : 'turns'}`,
    b.models.length > 1 ? `${b.models.length} models` : null,
    places.size > 1 ? placesSaid(places) : null,
    b.tokens ? `${formatTokens(b.tokens)} tokens` : null,
    b.seconds ? formatDuration(b.seconds) : null,
  ]
  return {
    model: b.models.length === 1 ? b.models[0]!.name : null,
    where: places.size === 1 ? ([...places][0] ?? null) : null,
    cost: cost.filter(Boolean).join(' · '),
  }
}
