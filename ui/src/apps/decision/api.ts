// Shapes of the decision app API (/api/v1/apps/decision) and the one place
// that maps server bodies onto them. The run, its ledger and the ADR report
// use the kernel run and report routes.

export interface Seat {
  roleId: string
  displayRole: string
  lineupRole: string
  persona: string
}

export interface DecisionProgram {
  programId: string
  name: string
  description: string
  assessors: Seat[]
  advocateLineupRoles: string[]
  adjudicator: Seat | null
  rounds: number
}

export interface OptionDraft {
  optionId: string
  label: string
}

/** The report template the decision app registers for every run. */
export const ADR_TEMPLATE = 'adr_review'
export const CHOICE = 'choice'
export const SUPPORTED = 'record_supports_decision'

type Json = Record<string, unknown>

function obj(value: unknown): Json {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Json) : {}
}

function str(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function toSeat(raw: unknown): Seat {
  const o = obj(raw)
  return { roleId: str(o.role_id), displayRole: str(o.display_role), lineupRole: str(o.lineup_role), persona: str(o.persona) }
}

export function toProgram(raw: unknown): DecisionProgram {
  const o = obj(raw)
  return {
    programId: str(o.program_id),
    name: str(o.name) || str(o.program_id),
    description: str(o.description),
    assessors: (Array.isArray(o.assessors) ? o.assessors : []).map(toSeat),
    advocateLineupRoles: Array.isArray(o.advocate_lineup_roles) ? o.advocate_lineup_roles.map(String) : [],
    adjudicator: o.adjudicator ? toSeat(o.adjudicator) : null,
    rounds: typeof o.rounds === 'number' ? o.rounds : 1,
  }
}

const OPTION_ID = /^[A-Za-z0-9_-]{1,40}$/

/**
 * What stops a launch, per option row and overall. Mirrors the server's
 * check (apps/decision/program.py): IDs of letters, digits, _ or -, at least
 * two options, distinct ignoring case.
 */
export function checkOptions(options: readonly OptionDraft[]): { rows: (string | null)[]; overall: string | null } {
  const seen = new Map<string, number>()
  const rows = options.map((o, i) => {
    const id = o.optionId.trim()
    if (!id) return 'Give the option a short ID, such as A.'
    if (!OPTION_ID.test(id)) return 'Use letters, digits, _ or - only, at most 40.'
    const key = id.toLowerCase()
    if (seen.has(key)) return `Same ID as option ${seen.get(key)! + 1}.`
    seen.set(key, i)
    return null
  })
  const filled = options.filter((o) => o.optionId.trim()).length
  return { rows, overall: filled < 2 ? 'A decision needs at least two options.' : null }
}

export function toLaunchOptions(options: readonly OptionDraft[]): { option_id: string; label: string }[] {
  return options.map((o) => ({ option_id: o.optionId.trim(), label: o.label.trim() }))
}

/** Option labels by ID, from the options the run spec keeps in its meta. */
export function optionLabels(meta: unknown): Record<string, string> {
  const options = obj(meta).options
  const list = Array.isArray(options) ? options : []
  return Object.fromEntries(list.map((raw) => [str(obj(raw).option_id), str(obj(raw).label)]))
}

/** What a run was started with, so a stopped decision can be started again as it was. */
export interface LaunchDraft {
  sourceId: string
  programId: string
  options: OptionDraft[]
  title: string
}

export function draftFromRun(body: unknown): LaunchDraft {
  const spec = obj(obj(body).spec)
  const meta = obj(spec.meta)
  const sources = Array.isArray(spec.sources) ? spec.sources : []
  const options = Array.isArray(meta.options) ? meta.options : []
  return {
    sourceId: str(sources[0]),
    programId: str(meta.program_id),
    options: options.map((raw) => ({ optionId: str(obj(raw).option_id), label: str(obj(raw).label) })),
    title: str(spec.title),
  }
}
