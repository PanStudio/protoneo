// What the last live check of each endpoint found (spec 09, honest states): a
// probe is a fact with a time, so a page can say "online, 3 models, checked
// 10:42" rather than guess. POST /models/discover returns its probes grouped by
// place: lists for the machine and the local network, one object per provider.

export interface LiveCheck {
  /** The endpoint id, a provider name, or a place whose whole probe failed. */
  id: string
  online: boolean
  models: number
  loaded: string | null
  error: string | null
  /** When the probe ran (ISO). */
  at: string
}

const record = (value: unknown): Record<string, unknown> | null =>
  typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null

function one(id: string, raw: Record<string, unknown>, at: string): LiveCheck {
  return {
    id,
    online: raw.online === true,
    models: Array.isArray(raw.models) ? raw.models.length : 0,
    loaded: typeof raw.loaded_model === 'string' ? raw.loaded_model : null,
    error: typeof raw.error === 'string' ? raw.error : null,
    at,
  }
}

/** The checks in a discover response, keyed by endpoint id or provider name. */
export function toChecks(body: unknown, at: string): Record<string, LiveCheck> {
  const results = record(record(body)?.results)
  const out: Record<string, LiveCheck> = {}
  for (const [place, value] of Object.entries(results ?? {})) {
    if (Array.isArray(value)) {
      for (const item of value) {
        const raw = record(item)
        const id = raw && (typeof raw.id === 'string' ? raw.id : typeof raw.name === 'string' ? raw.name : null)
        if (raw && id) out[id] = one(id, raw, at)
      }
    } else {
      const raw = record(value)
      if (raw) out[place] = one(place, raw, at)
    }
  }
  return out
}

const KEY = 'protoneo.system.checks'

function stored(id: string, value: unknown): LiveCheck | null {
  const c = record(value)
  if (!c || typeof c.at !== 'string' || typeof c.online !== 'boolean') return null
  return {
    id,
    online: c.online,
    models: typeof c.models === 'number' ? c.models : 0,
    loaded: typeof c.loaded === 'string' ? c.loaded : null,
    error: typeof c.error === 'string' ? c.error : null,
    at: c.at,
  }
}

export function readChecks(): Record<string, LiveCheck> {
  const out: Record<string, LiveCheck> = {}
  try {
    for (const [id, value] of Object.entries(record(JSON.parse(window.localStorage.getItem(KEY) ?? '{}')) ?? {})) {
      const check = stored(id, value)
      if (check) out[id] = check
    }
  } catch {
    // Unreadable storage starts the visit with no remembered checks.
  }
  return out
}

export function saveChecks(checks: Readonly<Record<string, LiveCheck>>): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(checks))
  } catch {
    // A full or blocked storage keeps the checks for this visit only.
  }
}
