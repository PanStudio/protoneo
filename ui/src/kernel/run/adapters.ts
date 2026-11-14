// Narrow local shapes for the run resources the console reads, and the one
// place that maps server bodies onto them. The generated OpenAPI types are
// approximate until the server publishes its own schema, so every body passes
// through these adapters as `unknown` and missing fields fall back to empty
// values instead of breaking the console.

export type RunStatus =
  | 'created'
  | 'queued'
  | 'running'
  | 'paused'
  | 'awaiting_human'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | (string & {})

export const TERMINAL_RUN_STATUSES: ReadonlySet<string> = new Set(['completed', 'failed', 'cancelled'])

export type ScaleKind = 'numeric' | 'ordinal' | 'categorical' | 'boolean' | 'text'

export interface Scale {
  kind: ScaleKind
  min: number | null
  max: number | null
  step: number | null
  labels: string[]
  options: string[]
}

export interface Criterion {
  criterionId: string
  title: string
  scale: Scale
}

export interface Participant {
  participantId: string
  role: string
  kind: string
  model: string | null
  capabilities: string[]
}

export interface RunInfo {
  runId: string
  app: string
  title: string
  status: RunStatus
  stopReason: string | null
  error: string | null
  createdAt: string | null
  startedAt: string | null
  finishedAt: string | null
  criteria: Criterion[]
  participants: Participant[]
  usage: Record<string, unknown>
  summary: Record<string, unknown>
  lineup: string | null
  /** App-owned spec metadata, passed through unread by the kernel (rule 4). */
  meta: Record<string, unknown>
  /** Top-level phases in protocol order: a sequence's phases, or the one protocol. */
  protocolPhases: string[]
}

/** The step index of a turn run outside the protocol's steps, such as the report writer's after the run. */
export const OFF_ROUTE = -1

export interface TurnRow {
  turnId: string
  /** The protocol step it ran in, or OFF_ROUTE. */
  stepIndex: number
  participantId: string
  kind: string
  phase: string
  round: number
  status: string
  attempts: number
  modelRequested: string | null
  modelServed: string | null
  latencyMs: number | null
  usage: Record<string, unknown>
  error: string | null
  violations: string[]
  /** When the turn finished, from the REST row; events do not carry it. */
  finishedAt?: string | null
}

export interface TurnDetail extends TurnRow {
  output: unknown
  prompt: unknown
  transcript: unknown
  /** JSON Schema of the response contract, present for human turns. */
  responseSchema: Record<string, unknown> | null
  /** What the turn asks of the human, present only while it awaits them. */
  task: TurnTask | null
}

export interface TurnTask {
  turnId: string
  participantId: string
  kind: string
  phase: string
  label: string
  instructions: string
  prompt: string
  contract: string
}

export type Verification = 'verified' | 'partially_verified' | 'unverified' | 'uncited' | 'not_applicable' | (string & {})

export interface LedgerCitation {
  spanId: string | null
  eventId: string | null
  quote: string
  status: string
}

export interface LedgerEntry {
  eventId: string
  seq: number
  turnId: string | null
  speaker: string
  kind: string
  criterionId: string | null
  targets: string[]
  addressedTo: string[]
  text: string
  value: unknown
  confidence: number | null
  citations: LedgerCitation[]
  verification: Verification
  tags: string[]
  /** App-owned detail, passed through unread by the kernel (rule 4). */
  ext?: Record<string, unknown>
  valid: boolean | null
  createdAt: string | null
}

export interface CurrentStance {
  value: unknown
  confidence: number | null
  eventId: string | null
}

export interface Crux {
  kind: 'criterion' | 'claim' | (string & {})
  criterionId: string | null
  eventId: string | null
  spread: number | null
  extremes: string[]
  openItems: string[]
}

export interface LedgerSnapshot {
  seq: number
  /** participant id to criterion id to current stance */
  stances: Record<string, Record<string, CurrentStance>>
  cruxes: Crux[]
  /** participant id to open event ids addressed to them */
  openItems: Record<string, string[]>
}

export interface Page<T> {
  items: T[]
  nextCursor: string | null
}

type Json = Record<string, unknown>

function obj(value: unknown): Json {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Json) : {}
}

function str(value: unknown, fallback = ''): string {
  return typeof value === 'string' ? value : fallback
}

function strOrNull(value: unknown): string | null {
  return typeof value === 'string' && value !== '' ? value : null
}

function num(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

function numOrNull(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : []
}

function strings(value: unknown): string[] {
  return list(value).map((v) => (typeof v === 'string' ? v : JSON.stringify(v)))
}

/** Violations may be plain strings or objects with a message. */
function messages(value: unknown): string[] {
  return list(value).map((v) => {
    if (typeof v === 'string') return v
    const o = obj(v)
    return str(o.message) || str(o.detail) || JSON.stringify(v)
  })
}

export function toPage<T>(body: unknown, item: (raw: unknown) => T): Page<T> {
  const o = obj(body)
  return { items: list(o.items).map(item), nextCursor: strOrNull(o.next_cursor) }
}

export function toScale(raw: unknown): Scale {
  const o = obj(raw)
  const kind = str(o.kind, 'text') as ScaleKind
  return {
    kind,
    min: numOrNull(o.min),
    max: numOrNull(o.max),
    step: numOrNull(o.step),
    labels: strings(o.labels),
    options: strings(o.options),
  }
}

export function criteriaFromSpec(spec: unknown): Criterion[] {
  return list(obj(spec).criteria).map((raw) => {
    const o = obj(raw)
    const criterionId = str(o.criterion_id)
    return { criterionId, title: str(o.title, criterionId), scale: toScale(o.scale) }
  })
}

export function participantsFromSpec(spec: unknown): Participant[] {
  return list(obj(spec).participants).map((raw) => {
    const o = obj(raw)
    const participantId = str(o.participant_id)
    return {
      participantId,
      role: str(o.role, participantId),
      kind: str(o.kind, 'ai'),
      model: strOrNull(o.model),
      capabilities: strings(o.capabilities),
    }
  })
}

function protocolPhases(spec: unknown): string[] {
  const protocol = obj(obj(spec).protocol)
  const phases = list(obj(protocol.params).phases).map((p) => str(obj(p).name)).filter(Boolean)
  if (phases.length) return phases
  return protocol.name ? [str(protocol.name)] : []
}

export function toRunInfo(body: unknown): RunInfo {
  const o = obj(body)
  return {
    runId: str(o.run_id) || str(o.id),
    app: str(o.app) || str(obj(o.spec).app),
    title: str(o.title) || str(obj(o.spec).title),
    status: str(o.status, 'created'),
    stopReason: strOrNull(o.stop_reason),
    error: typeof o.error === 'string' ? o.error : o.error ? JSON.stringify(o.error) : null,
    createdAt: strOrNull(o.created_at),
    startedAt: strOrNull(o.started_at),
    finishedAt: strOrNull(o.finished_at),
    criteria: criteriaFromSpec(o.spec),
    participants: participantsFromSpec(o.spec),
    usage: obj(o.usage),
    summary: obj(o.summary),
    lineup: strOrNull(obj(o.spec).lineup),
    meta: obj(obj(o.spec).meta),
    protocolPhases: protocolPhases(o.spec),
  }
}

export function toTurnRow(raw: unknown): TurnRow {
  const o = obj(raw)
  return {
    turnId: str(o.turn_id) || str(o.id),
    stepIndex: num(o.step_index, num(o.step, OFF_ROUTE)),
    participantId: str(o.participant_id),
    kind: str(o.kind),
    phase: str(o.phase),
    round: num(o.round),
    status: str(o.status, 'pending'),
    attempts: num(o.attempts),
    modelRequested: strOrNull(o.model_requested),
    modelServed: strOrNull(o.model_served),
    latencyMs: numOrNull(o.latency_ms),
    usage: obj(o.usage),
    error: strOrNull(o.error),
    violations: messages(o.violations),
    finishedAt: strOrNull(o.finished_at),
  }
}

function responseSchema(o: Json): Record<string, unknown> | null {
  // The contract location is not pinned yet; accept the likely spellings.
  const contract = obj(o.contract)
  for (const candidate of [o.response_schema, contract.schema, contract.json_schema, o.schema]) {
    const schema = obj(candidate)
    if (Object.keys(schema).length > 0) return schema
  }
  return null
}

function toTurnTask(raw: unknown): TurnTask | null {
  if (typeof raw !== 'object' || raw === null) return null
  const o = obj(raw)
  return {
    turnId: str(o.turn_id),
    participantId: str(o.participant_id),
    kind: str(o.kind),
    phase: str(o.phase),
    label: str(o.label),
    instructions: str(o.instructions),
    prompt: str(o.prompt),
    contract: str(o.contract),
  }
}

export function toTurnDetail(body: unknown): TurnDetail {
  const o = obj(body)
  return {
    ...toTurnRow(o),
    output: o.output ?? null,
    prompt: o.prompt ?? null,
    transcript: o.transcript ?? null,
    responseSchema: responseSchema(o),
    task: toTurnTask(o.task),
  }
}

function toCitation(raw: unknown): LedgerCitation {
  const o = obj(raw)
  return {
    spanId: strOrNull(o.span_id),
    eventId: strOrNull(o.event_id),
    quote: str(o.quote),
    status: str(o.status, 'not_checked'),
  }
}

export function toLedgerEntry(raw: unknown): LedgerEntry {
  const o = obj(raw)
  const seq = num(o.seq)
  return {
    eventId: str(o.event_id) || `e${seq}`,
    seq,
    turnId: strOrNull(o.turn_id),
    speaker: str(o.speaker, 'system'),
    kind: str(o.kind, 'note'),
    criterionId: strOrNull(o.criterion_id),
    targets: strings(o.targets),
    addressedTo: strings(o.addressed_to),
    text: str(o.text),
    value: o.value ?? null,
    confidence: numOrNull(o.confidence),
    citations: list(o.citations).map(toCitation),
    verification: str(o.verification, 'not_applicable'),
    tags: strings(o.tags),
    ext: obj(o.ext),
    valid: typeof o.valid === 'boolean' ? o.valid : null,
    createdAt: strOrNull(o.created_at),
  }
}

function toCrux(raw: unknown): Crux {
  const o = obj(raw)
  return {
    kind: str(o.kind, 'claim'),
    criterionId: strOrNull(o.criterion_id),
    eventId: strOrNull(o.event_id),
    spread: numOrNull(o.spread),
    extremes: strings(o.extremes),
    openItems: strings(o.open_items),
  }
}

export function toSnapshot(body: unknown): LedgerSnapshot {
  const o = obj(body)
  const stances: LedgerSnapshot['stances'] = {}
  // The server keys by criterion first; every reader here wants the participant first.
  for (const [criterionId, byParticipant] of Object.entries(obj(o.stances))) {
    for (const [participantId, raw] of Object.entries(obj(byParticipant))) {
      const s = obj(raw)
      const row = (stances[participantId] ??= {})
      row[criterionId] = { value: s.value ?? null, confidence: numOrNull(s.confidence), eventId: strOrNull(s.event_id) }
    }
  }
  const openItems: Record<string, string[]> = {}
  for (const [participantId, ids] of Object.entries(obj(o.open_items))) openItems[participantId] = strings(ids)
  return { seq: num(o.as_of_seq, num(o.seq, num(o.as_of))), stances, cruxes: list(o.cruxes).map(toCrux), openItems }
}

export function formatValue(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'string') return value
  if (typeof value === 'number') return Number.isInteger(value) ? String(value) : value.toFixed(2)
  return JSON.stringify(value)
}

/** Humans who may speak in an intervention, the run's chair first. The server
 *  takes any human participant; with none, interventions are refused. */
export function interventionSpeakers(participants: readonly Participant[]): Participant[] {
  const humans = participants.filter((p) => p.kind === 'human')
  const isChair = (p: Participant) => p.role.toLowerCase() === 'chair' || p.capabilities.includes('moderate')
  return [...humans.filter(isChair), ...humans.filter((p) => !isChair(p))]
}

/** The run's clerk reads free-text human answers; without one only structured answers work. */
export function hasClerk(participants: readonly Participant[]): boolean {
  return participants.some((p) => p.kind === 'ai' && p.capabilities.includes('clerk'))
}

export type InterventionKind = 'note' | 'question' | 'challenge' | 'answer'

/** A source passage a human points at. The server verifies the quote. */
export interface PassageCitation {
  spanId: string
  quote: string
}

export interface InterventionDraft {
  text: string
  kind: InterventionKind
  targets: string[]
  addressedTo: string[]
  participantId: string
  citations?: readonly PassageCitation[]
}

/** What a console emits when a citation is clicked: the citing event and its citation. */
export interface CitationSelection {
  eventId: string
  citation: LedgerCitation
}

export interface InterviewAnswer {
  turnId: string
  participantId: string
  question: string
  /** The ledger event of the question, once it committed. */
  questionEventId: string | null
  status: string
  text: string
  citations: LedgerCitation[]
  verification: string | null
  modelServed: string | null
  error: string | null
  violations: string[]
}

export function toInterviewAnswer(body: unknown): InterviewAnswer {
  const o = obj(body)
  return {
    turnId: str(o.turn_id),
    participantId: str(o.participant_id),
    question: str(o.question),
    questionEventId: strOrNull(o.question_event_id),
    status: str(o.status, 'accepted'),
    text: str(o.text) || str(o.answer),
    citations: list(o.citations).map(toCitation),
    verification: strOrNull(o.verification),
    modelServed: strOrNull(o.model_served),
    error: strOrNull(o.error),
    violations: messages(o.violations),
  }
}
