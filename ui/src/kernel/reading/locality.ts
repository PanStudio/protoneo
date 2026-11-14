// Where the model that answered ran. A desk signs its own panels with it at first
// paint, so it stays apart from the exchange card's words, which load with Ask.
import { whereOfRole } from '../settings/adapters'
import type { Where } from '../ui/PProvenance.vue'

/** Where the model ran (this machine, the local network, the cloud), from the lineup the reader seat uses; null when the lineup does not say. */
export function localityOf(model: string | null | undefined, roles: readonly { role: string; modelKey: string; route: string; locality: string; node?: string }[]): Where | null {
  if (!model) return null
  const role = roles.find((r) => r.route === model || r.modelKey === model)
  if (!role) return null
  const where = whereOfRole({ node: role.node ?? '', locality: role.locality })
  return where === 'machine' ? 'local' : where
}
