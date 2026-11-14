// Display helpers shared by the run console components.
import type { components } from '../api/schema'
import { statusLabel as kernelStatusLabel } from '../ui/status'
import type { Participant } from './adapters'

type TurnKind = components['schemas']['TurnKind']

export type Tone = 'ok' | 'warn' | 'danger' | 'accent' | 'live' | 'muted'

const STATUS_TONES: Record<string, Tone> = {
  running: 'live',
  queued: 'muted',
  created: 'muted',
  pending: 'muted',
  paused: 'warn',
  awaiting_human: 'accent',
  interrupted: 'warn',
  accepted: 'ok',
  completed: 'ok',
  failed: 'danger',
  cancelled: 'danger',
  skipped: 'muted',
}

export function statusTone(status: string | null | undefined): Tone {
  return STATUS_TONES[status ?? ''] ?? 'muted'
}

/** The kernel-wide label (ui/status), so a waiting human reads the same everywhere. */
export function statusLabel(status: string | null | undefined): string {
  return kernelStatusLabel(status)
}

const VERIFICATION_LABELS: Record<string, string> = {
  verified: 'Verified',
  partially_verified: 'Partly verified',
  unverified: 'Unverified',
  uncited: 'No citation',
  not_applicable: '',
}

export function verificationLabel(verification: string): string {
  return VERIFICATION_LABELS[verification] ?? verification
}

/** Claims that failed or skipped citation checks are flagged (rule 6). */
export function isFlagged(verification: string): boolean {
  return verification === 'unverified' || verification === 'uncited' || verification === 'partially_verified'
}

export function verificationTone(verification: string): Tone {
  if (verification === 'verified') return 'ok'
  if (verification === 'unverified') return 'danger'
  if (isFlagged(verification)) return 'warn'
  return 'muted'
}

/**
 * A participant's series number (1 to 6) from its roster index, as charts that
 * take a series number need it to match seriesColor; 0, the neutral, for none.
 */
export function seriesIndex(index: number): number {
  return index < 0 ? 0 : (index % 6) + 1
}

/** Categorical participant colors come from theme tokens, so both themes work. */
export function seriesColor(index: number): string {
  return `var(--pn-series-${seriesIndex(index)})`
}

/** "Technical soundness reviewer" → "Technical"; one-word roles stay whole. */
export function shortRole(role: string): string {
  const first = role.trim().split(/\s+/)[0] ?? role
  return first.length > 2 ? first : role
}

export interface Roster {
  label(participantId: string): string
  short(participantId: string): string
  color(participantId: string): string
  /** Participant id for an id or a role name, since some payloads key by role. */
  resolve(idOrRole: string): string | null
  /** The participant is a person (a human seat or your questions), not a model. */
  human?(participantId: string): boolean
  ids: readonly string[]
}

export function roster(participants: readonly Participant[]): Roster {
  const index = new Map(participants.map((p, i) => [p.participantId, i]))
  const roles = new Map(participants.map((p) => [p.participantId, p.role]))
  const byRole = new Map(participants.map((p) => [p.role, p.participantId]))
  const kinds = new Map(participants.map((p) => [p.participantId, p.kind]))
  // Service participants outside the spec (report writer, interviewer) read
  // as words: "p_report_writer" becomes "Report writer".
  const plain = (id: string) => {
    if (id.startsWith('probe:')) return 'Your questions'
    const words = id.replace(/^p_/, '').replace(/_/g, ' ')
    return words.charAt(0).toUpperCase() + words.slice(1)
  }
  const label = (id: string) => (id === 'system' ? 'System' : (roles.get(id) ?? plain(id)))
  return {
    label,
    short: (id) => (roles.has(id) ? shortRole(roles.get(id)!) : label(id)),
    color: (id) => (index.has(id) ? seriesColor(index.get(id)!) : 'var(--pn-text-faint)'),
    resolve: (key) => (index.has(key) ? key : (byRole.get(key) ?? null)),
    human: (id) => kinds.get(id) === 'human' || id.startsWith('probe:'),
    ids: participants.map((p) => p.participantId),
  }
}

const OUTCOMES: Record<string, string> = {
  completed: 'finished',
  stalemate: 'ended when positions stopped changing',
  converged: 'ended when the panel agreed',
  stable: 'ended when positions stopped changing',
  max_steps: 'reached its round limit',
  budget: 'hit its budget',
  skipped: 'was skipped',
  quorum_failed: 'did not reach a quorum',
}

/**
 * Plain words for a kernel stop reason such as
 * "completed: independent:completed; moderated_debate:stalemate (...); synthesize:completed".
 * Only phases that did something other than finish are mentioned.
 */
export function stopReasonText(reason: string | null | undefined): string {
  if (!reason) return ''
  const [head, rest] = reason.includes(': ') ? [reason.slice(0, reason.indexOf(': ')), reason.slice(reason.indexOf(': ') + 2)] : [reason, '']
  const notes = rest
    .split(';')
    .map((part) => part.trim().replace(/\s*\(.*\)$/, ''))
    .filter((part) => part.includes(':'))
    .map((part) => {
      const [phase, outcome] = part.split(':') as [string, string]
      return { phase: phase.replace(/_/g, ' '), outcome: outcome.trim() }
    })
    .filter((n) => n.outcome !== 'completed')
    .map((n) => `The ${n.phase} ${OUTCOMES[n.outcome] ?? n.outcome.replace(/_/g, ' ')}.`)
  const lead = head.charAt(0).toUpperCase() + head.slice(1).replace(/_/g, ' ')
  return [`${lead}.`, ...notes].join(' ')
}

export interface RunWords {
  /** The status in people words; undefined keeps the kernel label. */
  label?: string
  /** The raw reason (an exception, a stop code), for secondary mono detail. */
  detail?: string
  /** Why it stopped as one sentence, for the note over a stopped run. */
  sentence?: string
}

const RAW_ERROR = /^[\w.]*(Error|Exception|Timeout|Interrupt|Exit)\b|Traceback/
/** A kernel stop code: "independent:quorum_failed (4 of 5 turns accepted, 5 needed)". */
const STOP_CODE = /^([a-z][a-z_]*):([a-z][a-z_]*)(?:\s*\((.*)\))?$/
const QUORUM = /(\d+) of (\d+) turns accepted, (\d+) needed/

function stopCodeWords(error: string): RunWords | null {
  // A stop reason leads with its code again ("quorum_failed: independent:quorum_failed (…)").
  const m = STOP_CODE.exec(error.trim()) ?? STOP_CODE.exec(error.trim().replace(/^[a-z][a-z_]*:\s+/, ''))
  if (!m) return null
  const [, phase, code, note] = m as unknown as [string, string, string, string | undefined]
  const where = phase.replace(/_/g, ' ')
  const q = note ? QUORUM.exec(note) : null
  if (code === 'quorum_failed' && q)
    return {
      label: `Stopped: ${q[1]} ${q[1] === '1' ? 'turn' : 'turns'} accepted, ${q[3]} needed`,
      detail: error,
      sentence: `The ${where} phase needed ${q[3]} accepted turns and got ${q[1]}, so the run stopped.`,
    }
  const outcome = OUTCOMES[code] ?? code.replace(/_/g, ' ')
  return { label: `Stopped: the ${where} phase ${outcome}`, detail: error, sentence: `The ${where} phase ${outcome}, so the run stopped.` }
}

/**
 * A run's status as a person would say it. A raw exception is never the
 * headline: the label says the run stopped on an error and the exception
 * rides along as detail.
 */
export function runWords(status: string | null | undefined, error?: string | null, stopReason?: string | null): RunWords {
  if (status === 'awaiting_human') return { label: 'Waiting on you' }
  if (status === 'paused') return { label: 'Paused by you' }
  if (status === 'cancelled') return { label: 'Stopped: cancelled by you' }
  if (status !== 'failed') return {}
  if (error && RAW_ERROR.test(error)) return { label: 'Stopped by an error', detail: error }
  const coded = error ? stopCodeWords(error) : null
  if (coded) return coded
  const why = (error || stopReasonText(stopReason) || '').replace(/\.$/, '')
  return { label: why && why !== 'Error' && why !== 'Failed' ? `Stopped: ${why}` : 'Stopped by an error' }
}

export interface TurnFailure {
  /** What happened, as a sentence. */
  says: string
  /** Where to put it right, when there is somewhere. */
  fix: { label: string; to: string } | null
  /** The error as the server sent it, when the sentence does not carry it whole. */
  detail: string | null
}

/** The kernel records a failed turn as "ExceptionName: message". */
const TURN_ERROR = /^([A-Z][a-z]+(?:[A-Z][a-z]*)+):\s*([\s\S]*)$/
const SIGN_INS: readonly (readonly [RegExp, string])[] = [
  [/chatgpt|codex/i, 'ChatGPT'],
  [/claude/i, 'Claude'],
  [/copilot/i, 'GitHub Copilot'],
]
const SUBSCRIPTIONS = { label: 'Open subscriptions', to: '/settings/subscriptions' }

/** A failed turn's error as a person would say it, with where to fix it. */
export function turnFailure(error: string): TurnFailure {
  const raw = error.trim()
  const [, kind = '', message = raw] = TURN_ERROR.exec(raw) ?? []
  if (kind === 'LoginRequired') {
    const who = SIGN_INS.find(([re]) => re.test(message))?.[1]
    if (who && /refresh|expired|again/i.test(message)) return { says: `Your ${who} sign-in for this seat's model has expired.`, fix: SUBSCRIPTIONS, detail: raw }
    return { says: `This seat's model needs ${who ? `your ${who}` : 'a subscription'} sign-in.`, fix: SUBSCRIPTIONS, detail: raw }
  }
  if (kind === 'GatewayUnavailable') return { says: 'No model gateway answered for this seat.', fix: { label: 'Check the models', to: '/settings' }, detail: raw }
  if (kind === 'ContextBudgetExceeded') return { says: "The paper does not fit this seat's model.", fix: { label: 'Check the models', to: '/settings/models' }, detail: raw }
  const said = message.trim().replace(/\.$/, '')
  if (kind && said && said.length <= 160 && !/Traceback|\n/.test(said)) return { says: `This turn failed: ${said}.`, fix: null, detail: raw }
  if (kind || RAW_ERROR.test(raw)) return { says: 'This turn stopped on an error.', fix: null, detail: raw }
  return { says: raw, fix: null, detail: null }
}

export function formatMs(ms: number | null): string {
  if (ms === null) return ''
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`
}

/** How long a run took on the clock, start to finish, in seconds; null until it
 * finishes. Not `usage.wall_seconds`: that sums the turns' times, and seats that
 * work side by side make it longer than the run. */
export function elapsedSeconds(run: { startedAt: string | null; createdAt: string | null; finishedAt: string | null } | null | undefined): number | null {
  const from = Date.parse(run?.startedAt ?? run?.createdAt ?? '')
  const to = Date.parse(run?.finishedAt ?? '')
  return Number.isFinite(from) && Number.isFinite(to) && to > from ? (to - from) / 1000 : null
}

export function tokenCount(usage: Record<string, unknown>): number | null {
  const total = usage.total_tokens
  if (typeof total === 'number') return total
  const input = typeof usage.prompt_tokens === 'number' ? usage.prompt_tokens : usage.input_tokens
  const output = typeof usage.completion_tokens === 'number' ? usage.completion_tokens : usage.output_tokens
  if (typeof input === 'number' || typeof output === 'number') return Number(input ?? 0) + Number(output ?? 0)
  return null
}

export function formatTime(iso: string | null): string {
  if (!iso) return ''
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString()
}

// Routes served by a hosted provider; every other node runs on your own hardware.
const CLOUD_ROUTE = /^(codex|claude|copilot)\//
const LOOPBACK_NODE = /^(localhost|local|127\.0\.0\.1|::1)\//i

/** Where a model route runs, for provenance: this machine ("local"), another on the local network, or the cloud. */
export function modelWhere(route: string | null | undefined): 'local' | 'network' | 'cloud' | null {
  if (!route) return null
  if (CLOUD_ROUTE.test(route)) return 'cloud'
  return LOOPBACK_NODE.test(route) || !route.includes('/') ? 'local' : 'network'
}

const HUMAN_TURN_TITLES: Record<string, string> = {
  moderate: 'Steer the panel before it goes on',
  assess: 'Give your assessment',
  respond: 'Respond to the panel',
  vote: 'Cast your vote',
  synthesize: 'Write the synthesis',
  write: 'Write your part',
}

/** What a turn waiting on you asks, as an instruction: the checkpoint's own name, else its kind. */
export function humanTurnTitle(kind: string, label: string | null | undefined, who: string): string {
  return label || HUMAN_TURN_TITLES[kind] || `Answer as ${who}`
}

const TURN_TITLES: Record<TurnKind, string> = {
  assess: 'Assessment',
  respond: 'Response',
  cross_examine: 'Cross-examination',
  synthesize: 'Synthesis',
  adjudicate: 'Ruling',
  vote: 'Vote',
  moderate: 'Moderation',
  write: 'Write-up',
  interview: 'Answer to a question',
  clerk: 'Filed answer',
}

/** A turn's kind as a noun phrase: "Response, round 2". */
export function turnTitle(kind: string, round = 0): string {
  const name = TURN_TITLES[kind as TurnKind] ?? (kind ? kind.charAt(0).toUpperCase() + kind.slice(1).replace(/_/g, ' ') : 'Turn')
  return round > 1 ? `${name}, round ${round}` : name
}

const TURN_VERBS: Record<TurnKind, string> = {
  assess: 'assesses',
  respond: 'responds',
  cross_examine: 'cross-examines',
  synthesize: 'synthesizes',
  adjudicate: 'adjudicates',
  vote: 'votes',
  moderate: 'moderates',
  write: 'writes',
  interview: 'answers a question',
  clerk: 'files an answer',
}

/** What a seat does on a turn, after its name: "Judge adjudicates". */
export function turnVerb(kind: string): string {
  return TURN_VERBS[kind as TurnKind] ?? kind.replace(/_/g, ' ')
}

/** "14:02", for times within one run. */
export function clockTime(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
}

/**
 * A rejected turn's violations, one line per kind of problem: the same message
 * about different names ("addressed_to 'cost' …", "addressed_to 'risk' …")
 * becomes one line naming them all, with the contributions it was found in.
 * The turn's details keep every line as the server sent it.
 */
export function groupViolations(list: readonly string[]): string[] {
  const groups = new Map<string, { head: string; tail: string; names: string[]; where: string[] }>()
  for (const line of list) {
    const at = /^(\S+) \([^)]*\): (.*)$/s.exec(line)
    const body = at ? at[2]! : line
    const quoted = /'[^']*'/.exec(body)
    const head = quoted ? body.slice(0, quoted.index) : body
    const tail = quoted ? body.slice(quoted.index + quoted[0].length) : ''
    const key = `${head}\u0000${tail}`
    const g = groups.get(key) ?? { head, tail, names: [], where: [] }
    groups.set(key, g)
    if (quoted && !g.names.includes(quoted[0])) g.names.push(quoted[0])
    if (at && !g.where.includes(at[1]!)) g.where.push(at[1]!)
  }
  const either = (xs: string[]) => (xs.length < 2 ? (xs[0] ?? '') : `${xs.slice(0, -1).join(', ')} or ${xs.at(-1)}`)
  const both = (xs: string[]) => (xs.length < 2 ? (xs[0] ?? '') : `${xs.slice(0, -1).join(', ')} and ${xs.at(-1)}`)
  return [...groups.values()].map((g) => {
    const said = `${g.head}${either(g.names)}${g.tail}`
    return g.where.length ? `${said} (in ${both(g.where)})` : said
  })
}

/**
 * What a turn has written so far, as prose: the `text` of each contribution in
 * the JSON it streams, the last one possibly unfinished. Empty while the JSON
 * has no text yet; null when the stream is not JSON, so it shows as it comes.
 */
export function streamProse(raw: string): string[] | null {
  if (!/^\s*(?:```(?:json)?\s*)?[{[]/.test(raw)) return null
  const out: string[] = []
  for (const m of raw.matchAll(/"text"\s*:\s*"((?:[^"\\]|\\.)*)("?)/g)) {
    const body = m[2] ? m[1]! : m[1]!.replace(/\\(?:u[0-9a-fA-F]{0,3})?$/, '')
    let said: string
    try {
      said = JSON.parse(`"${body}"`) as string
    } catch {
      said = body.replace(/\\n/g, '\n').replace(/\\(["\\/])/g, '$1')
    }
    if (said.trim()) out.push(said)
  }
  return out
}

const DECISION_WORDS: [RegExp, (...m: string[]) => string][] = [
  [/^no current stances; not assessed$/, () => 'Not assessed. No seat took a stance on it.'],
  [/^median of (\d+) current stances?$/, (n) => `The median of ${n} stances.`],
  [/^confidence-weighted mean of (\d+) stances?$/, (n) => `The mean of ${n} stances, weighted by confidence.`],
  [/^majority of (\d+) current stances?$/, (n) => `The majority of ${n} stances.`],
  [/^majority tied between (\d+) values; unresolved$/, (n) => `Unresolved. The stances tie between ${n} values.`],
  [/^no chair decision; median of current stances$/, () => 'No chair decision, so the median of the stances.'],
  [/^no chair decision and no order to take a median; unresolved$/, () => 'Unresolved. No chair decision, and the scale has no order to take a median of.'],
  [/^chair decision (\S+) by .+$/, (id) => `The chair's decision, ${id}.`],
  [/^no decision rule; distribution of (\d+) stances recorded$/, (n) => `No decision rule. The ${n} stances stand as recorded.`],
]

/**
 * An event's text as it reads on the page. The system's decisions are terse
 * notes from the aggregator ("median of 2 current stances"); they read as
 * sentences. Everything a seat said shows exactly as it was said.
 */
export function eventText(event: { speaker: string; kind: string; text: string }): string {
  if (event.speaker !== 'system' || event.kind !== 'decision') return event.text
  for (const [re, say] of DECISION_WORDS) {
    const m = re.exec(event.text.trim())
    if (m) return say(...m.slice(1))
  }
  return event.text
}

/** A panelist reads the work and scores it; the other seats synthesize, judge or keep the record. */
export function isPanelist(capabilities: readonly string[]): boolean {
  return capabilities.includes('assess') || capabilities.includes('respond')
}

/** The machine seats in the words each app's own pages use: "4 panelists and a synthesizer",
 * "3 assessors, 3 advocates and a judge". A seat that both scores and argues is a panelist. */
export function seatWords(seats: readonly { role: string; kind?: string; capabilities: readonly string[] }[]): string {
  const counts = new Map<string, number>()
  const named: string[] = []
  for (const s of seats) {
    if (s.kind === 'human') continue
    const assess = s.capabilities.includes('assess')
    const respond = s.capabilities.includes('respond')
    const kind = assess && respond ? 'panelist' : assess ? 'assessor' : respond ? 'advocate' : null
    if (kind) counts.set(kind, (counts.get(kind) ?? 0) + 1)
    else named.push(s.role.toLowerCase())
  }
  const parts = [
    ...[...counts].map(([kind, n]) => (n === 1 ? `${/^[aeiou]/.test(kind) ? 'an' : 'a'} ${kind}` : `${n} ${kind}s`)),
    ...named.map((r) => `${/^[aeiou]/.test(r) ? 'an' : 'a'} ${r}`),
  ]
  return parts.length < 2 ? (parts[0] ?? '') : `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}`
}
