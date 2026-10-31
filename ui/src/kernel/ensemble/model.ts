// Ensemble results (architecture section 11): k panels over the same sources,
// their per-criterion decisions side by side, and the agreement statistics.
// One place maps the server body; flags become plain sentences here so the
// view never shows a raw flag code.

export interface CriterionAggregate {
  criterionId: string
  /** Each panel's decision in run order; null for a panel without one. */
  values: unknown[]
  median: unknown
  iqr: number | null
  agreement: number | null
  alpha: number | null
}

export interface Ensemble {
  ensembleId: string
  status: string
  runIds: string[]
  aggregates: CriterionAggregate[]
  flags: string[]
}

export type FlagTone = 'signal' | 'bad' | 'muted'

export interface FlagView {
  tone: FlagTone
  text: string
  runId: string | null
  criterionId: string | null
}

type Json = Record<string, unknown>

function obj(value: unknown): Json {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Json) : {}
}

function numOrNull(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

export function toEnsemble(body: unknown): Ensemble {
  const o = obj(body)
  return {
    ensembleId: String(o.ensemble_id ?? ''),
    status: typeof o.status === 'string' ? o.status : 'created',
    runIds: Array.isArray(o.run_ids) ? o.run_ids.map(String) : [],
    aggregates: (Array.isArray(o.aggregates) ? o.aggregates : []).map((raw) => {
      const a = obj(raw)
      return {
        criterionId: String(a.criterion_id ?? ''),
        values: Array.isArray(a.values) ? a.values : [],
        median: a.median ?? null,
        iqr: numOrNull(a.iqr),
        agreement: numOrNull(a.agreement),
        alpha: numOrNull(a.alpha),
      }
    }),
    flags: Array.isArray(o.flags) ? o.flags.map(String) : [],
  }
}

/** Below this agreement the server flags a criterion (ensemble.runner.LOW_AGREEMENT). */
export const LOW_AGREEMENT = 0.5

/**
 * A server flag in plain words. `panel_failed:<run>` names the panel by its
 * position; `low_agreement:<criterion>` names the criterion by its title.
 */
export function flagView(flag: string, runIds: readonly string[], titles: Readonly<Record<string, string>>, agreement: (criterionId: string) => number | null): FlagView {
  const at = flag.indexOf(':')
  const code = at < 0 ? flag : flag.slice(0, at)
  const ref = at < 0 ? '' : flag.slice(at + 1)
  if (code === 'panel_failed') {
    const n = runIds.indexOf(ref) + 1
    return {
      tone: 'bad',
      text: `Panel ${n > 0 ? n : ref} failed. Its run decided nothing, so every statistic below covers the other panels only.`,
      runId: ref,
      criterionId: null,
    }
  }
  if (code === 'low_agreement') {
    const a = agreement(ref)
    const share = a === null ? '' : ` (agreement ${a.toFixed(2)}, below ${LOW_AGREEMENT})`
    return {
      tone: 'signal',
      text: `The panels disagree on ${titles[ref] ?? ref}${share}. The median hides this split; read the panels' decisions before relying on it.`,
      runId: null,
      criterionId: ref,
    }
  }
  return { tone: 'muted', text: flag.replace(/_/g, ' '), runId: null, criterionId: null }
}
