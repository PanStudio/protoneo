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
  state: 'ok' | 'degraded' | 'unreachable' | 'unknown'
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
  const state = str(g.state, o.gateway === undefined ? 'unknown' : 'unknown')
  return {
    status: str(o.status, 'unknown'),
    version: str(o.version),
    gateway: {
      state: state === 'ok' || state === 'degraded' || state === 'unreachable' ? state : 'unknown',
      detail: typeof g.detail === 'string' ? g.detail : null,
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
    provider: str(o.provider, str(o.endpoint)),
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
