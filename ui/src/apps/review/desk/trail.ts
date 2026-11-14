// The Record tab's trail: what a machine stage says about itself in one pencil
// line, the model and where it ran when there is one, else the counts.
import { modelWhere } from '../../../kernel/run/display'
import { formatDuration, formatTokens } from '../../../kernel/ui/status'
import type { Band } from './record'

type Place = NonNullable<ReturnType<typeof modelWhere>>

/** Where a model ran, as the provenance line says it: the label, a tooltip and its icon. */
export const PLACES: Readonly<Record<Place, { word: string; title: string; icon: string }>> = {
  local: { word: 'This machine', title: 'Ran on this machine', icon: 'server' },
  network: { word: 'Local network', title: 'Ran on another machine on your network', icon: 'network' },
  cloud: { word: 'Cloud', title: 'Ran on a cloud model', icon: 'cloud' },
}

const PLACE_WORDS: Readonly<Record<Place, string>> = { local: 'this machine', network: 'the local network', cloud: 'cloud' }

/** The places a stage's models ran, said in one phrase: "this machine and cloud". */
function placesSaid(places: Set<ReturnType<typeof modelWhere>>): string {
  const words = (['local', 'network', 'cloud'] as const).filter((p) => places.has(p)).map((p) => PLACE_WORDS[p])
  return words.length > 1 ? `${words.slice(0, -1).join(', ')} and ${words.at(-1)}` : (words[0] ?? '')
}

/** A machine stage's signature: one model and where it ran when that is all, else the count, fact by fact. */
export function signature(b: Band): { model: string | null; where: ReturnType<typeof modelWhere>; cost: string[] } {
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
    cost: cost.filter((c): c is string => !!c),
  }
}
