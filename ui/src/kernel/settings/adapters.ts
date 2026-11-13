// Shapes for the system surfaces (health, models and lineup, providers,
// settings) and the one place that maps server bodies onto them. The server
// returns loosely typed dicts for these routes, so every field is read
// defensively.

export interface LineupRole {
  role: string
  modelKey: string
  route: string
  node: string
  family: string
  contextWindow: number | null
  thinking: boolean
  locality: string
}

export interface Lineup {
  name: string
  roles: LineupRole[]
}

export interface CatalogModel {
  id: string
  label: string
  provider: string
  locality: string
  family: string
  contextWindow: number | null
  capabilities: string[]
  available: boolean | null
  requiresLogin: boolean
  loggedIn: boolean | null
}

export interface Endpoint {
  id: string
  name: string
  url: string
  type: string
  enabled: boolean
  location: string
}

export interface Subscription {
  provider: string
  name: string
  loggedIn: boolean
  account: string | null
  plan: string | null
  expiresAt: string | null
  /** A v0.2 provider entry; its login route no longer exists. */
  legacy: boolean
  enabled: boolean
  experimental: boolean
  hint: string | null
  /** The terminal command for a login this machine's own CLI holds. */
  loginCommand: string | null
  routePrefix: string | null
}

export interface GatewayHealth {
  /** `unset`: the server was given no gateway; `unreachable`: it was given one it cannot use. */
  state: 'ok' | 'degraded' | 'unreachable' | 'unset' | 'unknown'
  detail: string | null
}

export interface SystemHealth {
  status: string
  version: string
  gateway: GatewayHealth
}

type Json = Record<string, unknown>
const obj = (v: unknown): Json => (typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Json) : {})
const str = (v: unknown, d = ''): string => (typeof v === 'string' ? v : d)
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null)
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : [])

export function toHealth(body: unknown): SystemHealth {
  const o = obj(body)
  const g = obj(o.gateway)
  const state = str(g.state, 'unknown')
  const detail = typeof g.detail === 'string' ? g.detail : null
  return {
    status: str(o.status, 'unknown'),
    version: str(o.version),
    gateway: {
      // The server says `unavailable` both when it was given no gateway and when the one it has fails.
      // A lineup names the gateway, so a lineup file that is not there means no gateway was given.
      state:
        state === 'ok' || state === 'degraded' || state === 'unreachable'
          ? state
          : state === 'unavailable'
            ? /^no (gateway\b|lineup file at )/i.test(detail ?? '')
              ? 'unset'
              : 'unreachable'
            : 'unknown',
      detail,
    },
  }
}

export function toLineup(raw: unknown): Lineup | null {
  const o = obj(raw)
  if (!o.name) return null
  const roles = Object.entries(obj(o.roles)).map(([role, v]) => {
    const r = obj(v)
    return {
      role,
      modelKey: str(r.model_key),
      route: str(r.route),
      node: str(r.node),
      family: str(r.family),
      contextWindow: num(r.context_window),
      thinking: r.thinking === true,
      locality: str(r.locality, /^(codex|claude|copilot)\//.test(str(r.route)) ? 'cloud' : 'lan'),
    }
  })
  return { name: str(o.name), roles }
}

export function toCatalogModel(raw: unknown): CatalogModel {
  const o = obj(raw)
  const id = str(o.id, str(o.model_id, str(o.name)))
  return {
    id,
    label: str(o.display_name, str(o.label, id)),
    provider: str(o.provider, str(o.provider_id, str(o.endpoint))),
    locality: str(o.locality, str(o.location, 'unknown')),
    family: str(o.family),
    contextWindow: num(o.context_window) ?? num(o.context_length),
    capabilities: list(o.capabilities).map(String),
    available: typeof o.available === 'boolean' ? o.available : null,
    requiresLogin: o.requires_login === true,
    loggedIn: typeof o.logged_in === 'boolean' ? o.logged_in : null,
  }
}

export function toModels(body: unknown): { lineup: Lineup | null; catalog: CatalogModel[] } {
  const o = obj(body)
  const catalog = Array.isArray(o.catalog) ? o.catalog : list(obj(o.catalog).models)
  return { lineup: toLineup(o.lineup), catalog: catalog.map(toCatalogModel) }
}

export function toProviders(body: unknown): { endpoints: Endpoint[]; subscriptions: Subscription[] } {
  const o = obj(body)
  return {
    endpoints: list(o.endpoints).map((raw) => {
      const e = obj(raw)
      return {
        id: str(e.id),
        name: str(e.display_name, str(e.id)),
        url: str(e.url),
        type: str(e.type),
        enabled: e.enabled === true,
        location: str(e.location),
      }
    }),
    subscriptions: list(o.subscriptions).map((raw) => {
      const s = obj(raw)
      return {
        provider: str(s.provider),
        name: str(s.display_name, str(s.provider)),
        loggedIn: s.logged_in === true,
        account: typeof s.account_email === 'string' ? s.account_email : null,
        plan: typeof s.plan === 'string' ? s.plan : null,
        expiresAt: typeof s.expires_at === 'string' ? s.expires_at : null,
        legacy: 'oauth_experimental' in s || 'connection_hint' in s,
        enabled: s.oauth_enabled !== false,
        experimental: s.oauth_experimental === true,
        hint: typeof s.connection_hint === 'string' ? s.connection_hint : null,
        loginCommand: typeof s.login_command === 'string' ? s.login_command : null,
        routePrefix: typeof s.route_prefix === 'string' ? s.route_prefix : null,
      }
    }),
  }
}

/** Groups lineup roles by the node that serves them, for readiness views. */
export function nodesOf(lineup: Lineup | null): { node: string; models: { key: string; route: string; roles: string[]; thinking: boolean }[] }[] {
  const nodes = new Map<string, Map<string, { key: string; route: string; roles: string[]; thinking: boolean }>>()
  for (const r of lineup?.roles ?? []) {
    const node = r.node || r.route.split('/')[0] || 'unknown'
    const models = nodes.get(node) ?? new Map()
    const m = models.get(r.route) ?? { key: r.modelKey, route: r.route, roles: [], thinking: false }
    m.roles.push(r.role)
    m.thinking ||= r.thinking
    models.set(r.route, m)
    nodes.set(node, models)
  }
  return [...nodes].map(([node, models]) => ({ node, models: [...models.values()] }))
}

/** "edge/ornith1.5-35b-moe-q4km" → "ornith1.5-35b-moe-q4km". */
export function modelName(route: string): string {
  return route.includes('/') ? route.slice(route.indexOf('/') + 1) : route
}

export type RoleGroupId = 'seats' | 'writers' | 'reading'

export interface RoleGroup {
  id: RoleGroupId
  label: string
  description: string
  roles: LineupRole[]
}

const WRITER_ROLES = /^(synthesizer|report_writer|judge|clerk|moderator)$|(writer|synth)/i

/** Human-readable name for a dotted or underscored role key ("panel.technical" → "Technical"). */
export function roleLabel(role: string): string {
  const leaf = role.includes('.') ? role.slice(role.lastIndexOf('.') + 1) : role
  const words = leaf.replace(/_/g, ' ').trim()
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : role
}

/** Classifies a lineup role key into Panel seats, Writers or Reading. */
export function roleGroupOf(role: string): RoleGroupId {
  if (role.startsWith('panel.') || role.startsWith('seat.')) return 'seats'
  if (WRITER_ROLES.test(role)) return 'writers'
  return 'reading'
}

/** Groups lineup roles data-driven by role prefix and responsibility (spec 08, section 8). */
export function groupLineupRoles(roles: readonly LineupRole[]): RoleGroup[] {
  const buckets: Record<RoleGroupId, LineupRole[]> = { seats: [], writers: [], reading: [] }
  for (const r of roles) buckets[roleGroupOf(r.role)].push(r)
  const meta: { id: RoleGroupId; label: string; description: string }[] = [
    { id: 'seats', label: 'Panel seats', description: 'Independent seats that assess the source and debate.' },
    { id: 'writers', label: 'Writers', description: 'Synthesis, report drafting and adjudication roles.' },
    { id: 'reading', label: 'Reading', description: 'Figure description, structure analysis and fast extraction.' },
  ]
  return meta.filter((m) => buckets[m.id].length > 0).map((m) => ({ ...m, roles: buckets[m.id] }))
}

/** Notice when two or more panel seats share one underlying model route. */
export function seatDiversityNotice(seats: readonly LineupRole[]): string | null {
  if (seats.length < 2) return null
  const counts = new Map<string, number>()
  for (const s of seats) {
    const name = modelName(s.route) || s.modelKey
    counts.set(name, (counts.get(name) ?? 0) + 1)
  }
  if (counts.size === 1) {
    const [only] = counts.keys()
    return `All ${seats.length} panel seats share ${only}. Seat diversity comes from scoped mandates rather than separate models.`
  }
  const shared = [...counts.entries()].filter(([, n]) => n > 1)
  if (!shared.length) return null
  const parts = shared.map(([m, n]) => `${n} seats share ${m}`).join(', ')
  return `${parts} (${counts.size} distinct models across ${seats.length} panel seats).`
}

/** Where a model runs, in the words a person uses for it. */
export type Where = 'machine' | 'network' | 'cloud'

export const WHERE_LABEL: Readonly<Record<Where, string>> = {
  machine: 'This machine',
  network: 'Local network',
  cloud: 'Cloud',
}

const LOOPBACK = /^(localhost|local|127\.0\.0\.1|::1)$/i

/** A lineup role runs on this machine, on another node of the local network, or in the cloud. */
export function whereOfRole(r: Pick<LineupRole, 'node' | 'locality'>): Where {
  if (r.locality === 'cloud') return 'cloud'
  if (LOOPBACK.test(r.node) || r.locality === 'localhost') return 'machine'
  return 'network'
}

/** A model server's `location` setting ("localhost" or "lan"). */
export function whereOfEndpoint(location: string): Where {
  return location === 'localhost' ? 'machine' : 'network'
}

/** The subscription a cloud route signs in through: by its route prefix, else by provider name. */
export function subscriptionFor(route: string, subs: readonly Subscription[]): Subscription | null {
  const live = subs.filter((s) => !s.legacy)
  const byPrefix = live.find((s) => s.routePrefix && route.startsWith(s.routePrefix))
  if (byPrefix) return byPrefix
  const head = route.includes('/') ? route.slice(0, route.indexOf('/')) : ''
  return head ? (live.find((s) => s.provider.toLowerCase().includes(head.toLowerCase())) ?? null) : null
}

/** A cloud sign-in that some of these routes run on but nobody has signed in to, and how many wait on it. */
export interface SignInWanted {
  provider: string
  name: string
  seats: number
}

export function signInsWanted(routes: readonly string[], subs: readonly Subscription[]): SignInWanted[] {
  const out = new Map<string, SignInWanted>()
  for (const route of routes) {
    const sub = subscriptionFor(route, subs)
    if (!sub || sub.loggedIn) continue
    const m = out.get(sub.provider) ?? { provider: sub.provider, name: sub.name, seats: 0 }
    m.seats += 1
    out.set(sub.provider, m)
  }
  return [...out.values()]
}

export interface NodeModel {
  route: string
  name: string
  roles: LineupRole[]
}

export interface LineupNode {
  node: string
  where: Where
  models: NodeModel[]
}

/** The lineup seen from the machines: each node, where it runs, its models and the seats on each. */
export function lineupNodes(lineup: Lineup | null): LineupNode[] {
  const nodes = new Map<string, LineupNode>()
  for (const r of lineup?.roles ?? []) {
    const id = r.node || r.route.split('/')[0] || 'unknown'
    const node = nodes.get(id) ?? { node: id, where: whereOfRole(r), models: [] }
    let model = node.models.find((m) => m.route === r.route)
    if (!model) {
      model = { route: r.route, name: modelName(r.route) || r.modelKey, roles: [] }
      node.models.push(model)
    }
    model.roles.push(r)
    nodes.set(id, node)
  }
  const order: Record<Where, number> = { machine: 0, network: 1, cloud: 2 }
  return [...nodes.values()].sort((a, b) => order[a.where] - order[b.where])
}

type SeatRoute = Pick<LineupRole, 'role' | 'route' | 'thinking'>

export interface SeatChange {
  role: string
  /** Route in the lineup in use; null when that lineup has no such seat. */
  from: string | null
  to: string | null
  /** The model stays but starts or stops thinking first. */
  thinking: boolean
}

/** The seats that would change if the server started with `next` instead of `current`, panel seats first. */
export function lineupChanges(current: readonly SeatRoute[], next: readonly SeatRoute[]): SeatChange[] {
  const was = new Map(current.map((r) => [r.role, r]))
  const now = new Map(next.map((r) => [r.role, r]))
  const order: Record<RoleGroupId, number> = { seats: 0, writers: 1, reading: 2 }
  return [...new Set([...was.keys(), ...now.keys()])]
    .map((role) => ({ role, a: was.get(role), b: now.get(role) }))
    .filter(({ a, b }) => a?.route !== b?.route || a?.thinking !== b?.thinking)
    .map(({ role, a, b }) => ({ role, from: a?.route ?? null, to: b?.route ?? null, thinking: !!a && !!b && a.route === b.route }))
    .sort((x, y) => order[roleGroupOf(x.role)] - order[roleGroupOf(y.role)])
}
