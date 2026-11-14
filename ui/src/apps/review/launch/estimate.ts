// What a launch tends to take, read from the review runs that finished on this
// server rather than from a model, and where its seats run.
import { subscriptionFor, type Subscription } from '../../../kernel/settings/adapters'
import { isPanelist, type Casting, type Seat } from '../api'

export interface LaunchEstimate {
  /** Median wall time of one panel, in seconds. */
  seconds: number
  /** Median tokens of one panel, when recorded. */
  tokens: number | null
  /** Median metered cost of one panel in US dollars; 0 when nothing was metered. */
  cost: number | null
  n: number
}

interface FinishedRun {
  app: string
  status: string
  usage: Record<string, unknown>
}

function median(values: number[]): number | null {
  if (!values.length) return null
  const sorted = [...values].sort((a, b) => a - b)
  return sorted[Math.floor(sorted.length / 2)]!
}

function numbers(runs: readonly FinishedRun[], key: string): number[] {
  return runs.map((r) => Number(r.usage[key])).filter((v) => Number.isFinite(v) && v >= 0)
}

export function launchEstimate(runs: readonly FinishedRun[]): LaunchEstimate | null {
  const done = runs.filter((r) => r.app === 'review' && r.status === 'completed' && Number(r.usage.wall_seconds) > 0)
  const seconds = median(numbers(done, 'wall_seconds'))
  if (seconds === null) return null
  return { seconds, tokens: median(numbers(done, 'total_tokens')), cost: median(numbers(done, 'cost_usd')), n: done.length }
}

export interface SeatPlaces {
  local: Seat[]
  cloud: Seat[]
  /** The nodes the local seats are served from. */
  nodes: string[]
}

/** Every seat that reads the submission: the panel, then whoever writes and audits its report. */
export function castSeats(casting: Casting | null): Seat[] {
  return casting ? [...casting.seats, ...casting.after] : []
}

export function seatPlaces(casting: Casting | null): SeatPlaces {
  const seats = castSeats(casting)
  const local = seats.filter((s) => s.locality !== 'cloud')
  return { local, cloud: seats.filter((s) => s.locality === 'cloud'), nodes: [...new Set(local.map((s) => s.node).filter(Boolean))] }
}

function list(items: string[]): string {
  return items.length < 2 ? (items[0] ?? '') : `${items.slice(0, -1).join(', ')} and ${items.at(-1)}`
}

/** The seats of a cast on a cloud sign-in nobody holds, by the sign-in they wait on. */
export function castSignIn(casting: Casting | null, subs: readonly Subscription[]): { name: string; seats: Seat[]; line: string } | null {
  const waiting = castSeats(casting).map((seat) => ({ seat, sub: subscriptionFor(seat.route, subs) })).filter((x) => x.sub && !x.sub.loggedIn)
  const first = waiting[0]?.sub
  if (!first) return null
  const seats = waiting.filter((x) => x.sub?.provider === first.provider).map((x) => x.seat)
  const one = seats.length === 1
  return {
    name: first.name,
    seats,
    line: `The ${list(seats.map((s) => s.displayRole))} ${one ? 'seat runs' : 'seats run'} on ${first.name}, and this server is not signed in to it. Sign in, then start: without it ${one ? 'that seat fails' : 'they fail'} and the panel stops short.`,
  }
}

/** Who sits, as the review page will count them: "4 panelists, a synthesizer and a
 * report writer", and where: "5 local, 1 cloud". */
export function castLine(casting: Casting): { who: string; where: string } {
  const seats = castSeats(casting)
  const n = seats.filter((s) => isPanelist(s.capabilities)).length
  const others = seats.filter((s) => !isPanelist(s.capabilities)).map((s) => s.displayRole.toLowerCase())
  const who = list([...(n ? [`${n} ${n === 1 ? 'panelist' : 'panelists'}`] : []), ...others.map((r) => `${/^[aeiou]/.test(r) ? 'an' : 'a'} ${r}`)])
  const { local, cloud } = seatPlaces(casting)
  return { who, where: `${local.length} local, ${cloud.length} cloud` }
}

/** "4 seats run on your nodes (gpu and edge), 2 in the cloud." */
export function whereLine(places: SeatPlaces): string | null {
  const { local, cloud, nodes } = places
  if (!local.length && !cloud.length) return null
  const seats = (n: number): string => `${n} ${n === 1 ? 'seat' : 'seats'}`
  const on = nodes.length ? ` (${list(nodes)})` : ''
  if (!cloud.length) return `All ${seats(local.length)} run on your own nodes${on}. Nothing goes to a cloud model.`
  if (!local.length) return `All ${seats(cloud.length)} run in the cloud.`
  return `${seats(local.length)} run on your own nodes${on}, ${cloud.length} in the cloud.`
}

/** An estimate is rough: past two minutes it rounds to the minute. */
export function roughly(seconds: number): number {
  return seconds >= 120 ? Math.round(seconds / 60) * 60 : Math.round(seconds)
}
