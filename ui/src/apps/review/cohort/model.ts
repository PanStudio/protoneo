// Batches and their cohort table: server shapes, and the plain words for
// item states and cohort flags.
type Json = Record<string, unknown>
const obj = (v: unknown): Json => (typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Json) : {})
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : [])
const str = (v: unknown, d = ''): string => (typeof v === 'string' ? v : d)
const strOrNull = (v: unknown): string | null => (typeof v === 'string' && v ? v : null)
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null)

export interface BatchItem {
  itemKey: string
  inputName: string
  jobId: string | null
  runId: string | null
  status: string
  error: string | null
}

export interface Batch {
  batchId: string
  programId: string
  label: string
  role: string
  createdAt: string | null
  running: boolean
  concurrency: number | null
  counts: Record<string, number>
  items: BatchItem[]
}

export type Decision = number | string | boolean | null

export interface CohortRow {
  itemKey: string
  status: string
  rank: number | null
  title: string
  runId: string | null
  error: string | null
  decisions: Record<string, Decision>
  labels: Record<string, string | null>
  spread: Record<string, number | null>
  openCruxes: number
  citationRate: number | null
  flags: string[]
  compliance: string[] | null
}

export interface Cohort {
  batchId: string
  programId: string
  label: string
  criteria: string[]
  rankBy: string | null
  rows: CohortRow[]
  calibration: Record<string, Record<string, number>>
}

export interface CriterionInfo {
  criterionId: string
  title: string
  min: number
  max: number
  labels: string[]
  kind: string
}

export function toBatch(raw: unknown): Batch {
  const o = obj(raw)
  const counts: Record<string, number> = {}
  for (const [k, v] of Object.entries(obj(o.counts))) if (typeof v === 'number') counts[k] = v
  return {
    batchId: str(o.batch_id),
    programId: str(o.program_id),
    label: str(o.label, str(o.batch_id)),
    role: str(o.role),
    createdAt: strOrNull(o.created_at),
    running: o.running === true,
    concurrency: num(o.concurrency),
    counts,
    items: list(o.items).map((r) => {
      const i = obj(r)
      return { itemKey: str(i.item_key), inputName: str(i.input_name), jobId: strOrNull(i.job_id), runId: strOrNull(i.run_id), status: str(i.status, 'pending'), error: strOrNull(i.error) }
    }),
  }
}

function values(raw: unknown): Record<string, Decision> {
  const out: Record<string, Decision> = {}
  for (const [k, v] of Object.entries(obj(raw))) out[k] = typeof v === 'number' || typeof v === 'string' || typeof v === 'boolean' ? v : null
  return out
}

export function toCohort(body: unknown): Cohort {
  const o = obj(body)
  const calibration: Record<string, Record<string, number>> = {}
  for (const [c, counts] of Object.entries(obj(o.calibration))) {
    calibration[c] = {}
    for (const [v, n] of Object.entries(obj(counts))) if (typeof n === 'number') calibration[c][v] = n
  }
  return {
    batchId: str(o.batch_id),
    programId: str(o.program_id),
    label: str(o.label),
    criteria: list(o.criteria).map(String),
    rankBy: strOrNull(o.rank_by),
    calibration,
    rows: list(o.rows).map((r) => {
      const x = obj(r)
      const labels: Record<string, string | null> = {}
      for (const [k, v] of Object.entries(obj(x.labels))) labels[k] = strOrNull(v)
      const spread: Record<string, number | null> = {}
      for (const [k, v] of Object.entries(obj(x.spread))) spread[k] = num(v)
      return {
        itemKey: str(x.item_key),
        status: str(x.status),
        rank: num(x.rank),
        title: str(x.title),
        runId: strOrNull(x.run_id),
        error: strOrNull(x.error),
        decisions: values(x.decisions),
        labels,
        spread,
        openCruxes: num(x.open_cruxes) ?? 0,
        citationRate: num(x.citation_rate),
        flags: list(x.flags).map(String),
        compliance: Array.isArray(x.compliance) ? x.compliance.map(String) : null,
      }
    }),
  }
}

export function toCriteria(program: unknown): CriterionInfo[] {
  return list(obj(program).criteria).map((raw) => {
    const c = obj(raw)
    const scale = obj(c.scale)
    return { criterionId: str(c.criterion_id), title: str(c.title, str(c.criterion_id)), min: num(scale.min) ?? 1, max: num(scale.max) ?? 5, labels: list(scale.labels).map(String), kind: str(scale.kind, 'ordinal') }
  })
}

const FLAGS: Record<string, string> = {
  low_evidence: 'Low evidence: under 90% of quotes verified',
  over_page_limit: 'Over the page limit',
  anonymity_leak: 'Names the authors',
  incomplete_references: 'Incomplete references',
  missing_sections: 'Missing required sections',
}

/** A cohort flag in words. `signal` marks panel disagreement, the only use of the signal color. */
export function flagText(flag: string, title: (criterionId: string) => string): { text: string; signal: boolean } {
  if (flag.startsWith('split:')) return { text: `Split on ${title(flag.slice(6))}`, signal: true }
  return { text: FLAGS[flag] ?? flag.replace(/_/g, ' '), signal: false }
}

/** A row's flags in words: every split criterion on one line, then each other flag. */
export function rowFlags(flags: readonly string[], compliance: readonly string[] | null, title: (criterionId: string) => string): { split: string | null; others: string[] } {
  const splits = flags.filter((f) => f.startsWith('split:')).map((f) => title(f.slice(6)))
  const others = [...flags.filter((f) => !f.startsWith('split:')), ...(compliance ?? []).filter((c) => !flags.includes(c))]
  return { split: splits.length ? `Split on ${splits.join(', ')}` : null, others: others.map((f) => flagText(f, title).text) }
}

export const ITEM_STATUS: Record<string, string> = {
  pending: 'Waiting',
  running: 'Reviewing',
  completed: 'Done',
  failed: 'Failed',
  stopped: 'Stopped',
}

/** Batch documents the server keeps; the folder picker sends only these. */
export const DOCUMENT_SUFFIXES = ['.pdf', '.md', '.markdown', '.tex', '.zip']

export function isDocument(name: string): boolean {
  const lower = name.toLowerCase()
  return DOCUMENT_SUFFIXES.some((s) => lower.endsWith(s)) && !lower.split('/').some((part) => part.startsWith('.'))
}

export interface PlannedItem {
  key: string
  document: string | null
  files: string[]
  problem: string | null
}

const stem = (name: string) => name.replace(/\.[^.]+$/, '')

/**
 * How the server groups the picked paths into submissions, as
 * `protoneo review batch` groups a directory: documents directly in the
 * picked folder are one submission each; otherwise each packet folder is
 * one, whose main document is named after it or is its only document.
 */
export function planItems(paths: readonly string[]): PlannedItem[] {
  const parts = paths.filter(isDocument).map((p) => p.split('/').filter(Boolean))
  const tops = new Set(parts.map((p) => (p.length > 1 ? p[0] : '')))
  const rel = tops.size === 1 && !tops.has('') ? parts.map((p) => p.slice(1)) : parts
  const direct = rel.filter((p) => p.length === 1)
  if (direct.length) return direct.map((p) => ({ key: stem(p[0]!), document: p[0]!, files: [p[0]!], problem: null })).sort((a, b) => a.key.localeCompare(b.key))
  const packets = new Map<string, string[]>()
  for (const p of rel) if (p.length === 2) packets.set(p[0]!, [...(packets.get(p[0]!) ?? []), p[1]!])
  return [...packets.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([key, files]) => {
      const named = files.filter((f) => stem(f) === key)
      const doc = named.length === 1 ? named[0]! : files.length === 1 ? files[0]! : null
      return { key, document: doc, files, problem: doc ? null : `${files.length} documents and none is named ${key}.*` }
    })
}

export interface CalibrationBar {
  value: Decision
  count: number
  label: string | null
}

/**
 * One bar per scale step, then any value off the steps. The server keys the
 * counts by the decision as text: "2", "2.5", and "True" or "False" for a
 * boolean criterion.
 */
export function calibrationBars(c: CriterionInfo, counts: Record<string, number>): CalibrationBar[] {
  if (c.kind === 'boolean')
    return [false, true].map((v) => ({ value: v, count: counts[v ? 'True' : 'False'] ?? 0, label: v ? 'Yes' : 'No' }))
  const bars: CalibrationBar[] = []
  for (let v = c.min, i = 0; v <= c.max; v += 1, i += 1) bars.push({ value: v, count: counts[String(v)] ?? 0, label: c.labels[i] ?? null })
  for (const [k, n] of Object.entries(counts)) {
    if (bars.some((b) => String(b.value) === k)) continue
    bars.push({ value: Number.isNaN(Number(k)) ? k : Number(k), count: n, label: null })
  }
  return bars
}
