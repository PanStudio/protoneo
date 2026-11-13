// The Record tab's trail: what a machine stage says about itself in one pencil
// line, the model and where it ran when there is one, else the counts.
import { modelWhere } from '../../../kernel/run/display'
import { formatDuration, formatTokens } from '../../../kernel/ui/status'
import type { Band } from './record'

/** A machine stage's signature: one model and where it ran when that is all, else the count. */
export function signature(b: Band): { model: string | null; where: 'local' | 'cloud' | null; cost: string } {
  const places = new Set(b.models.map((m) => modelWhere(m.name)))
  const n = b.models.reduce((sum, m) => sum + m.turns, 0)
  const cost = [
    `${n} ${n === 1 ? 'turn' : 'turns'}`,
    b.models.length > 1 ? `${b.models.length} models` : null,
    places.size > 1 ? 'this machine and cloud' : null,
    b.tokens ? `${formatTokens(b.tokens)} tokens` : null,
    b.seconds ? formatDuration(b.seconds) : null,
  ]
  return {
    model: b.models.length === 1 ? b.models[0]!.name : null,
    where: places.size === 1 ? ([...places][0] ?? null) : null,
    cost: cost.filter(Boolean).join(' · '),
  }
}
