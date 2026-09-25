// Display helpers shared by the run console components.
import type { Participant } from './adapters'

export type Tone = 'ok' | 'warn' | 'danger' | 'accent' | 'muted'

const STATUS_TONES: Record<string, Tone> = {
  running: 'accent',
  queued: 'muted',
  created: 'muted',
  pending: 'muted',
  paused: 'warn',
  awaiting_human: 'warn',
  accepted: 'ok',
  completed: 'ok',
  failed: 'danger',
  cancelled: 'danger',
  skipped: 'muted',
}

export function statusTone(status: string | null | undefined): Tone {
  return STATUS_TONES[status ?? ''] ?? 'muted'
}

export function statusLabel(status: string | null | undefined): string {
  return (status ?? 'unknown').replace(/_/g, ' ')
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

// Categorical colors for participants, chosen to stay distinct on white.
const SERIES_COLORS = ['#2f5d8a', '#b5562a', '#2e7d4f', '#7a4ea3', '#9a6a00', '#1f7f86', '#a33b62', '#5f5f5a']

export function seriesColor(index: number): string {
  return SERIES_COLORS[index % SERIES_COLORS.length]!
}

export interface Roster {
  label(participantId: string): string
  color(participantId: string): string
}

export function roster(participants: readonly Participant[]): Roster {
  const index = new Map(participants.map((p, i) => [p.participantId, i]))
  const roles = new Map(participants.map((p) => [p.participantId, p.role]))
  return {
    label: (id) => (id === 'system' ? 'system' : (roles.get(id) ?? id)),
    color: (id) => (index.has(id) ? seriesColor(index.get(id)!) : 'var(--pn-text-faint)'),
  }
}

export function formatMs(ms: number | null): string {
  if (ms === null) return ''
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`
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
