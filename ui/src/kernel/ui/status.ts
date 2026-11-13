// Status vocabulary shared by every list and header. Kernel statuses map to a
// tone and a plain label; unknown statuses render as-is, muted.
export type StatusTone = 'ok' | 'warn' | 'bad' | 'live' | 'you' | 'muted'

const TONES: Record<string, StatusTone> = {
  running: 'live',
  building: 'live',
  reporting: 'live',
  parsing: 'live',
  queued: 'muted',
  created: 'muted',
  pending: 'muted',
  waiting: 'muted',
  paused: 'warn',
  interrupted: 'warn',
  awaiting_human: 'you',
  accepted: 'ok',
  completed: 'ok',
  ready: 'ok',
  done: 'ok',
  failed: 'bad',
  rejected: 'bad',
  cancelled: 'bad',
  skipped: 'muted',
}

const LABELS: Record<string, string> = {
  awaiting_human: 'Waiting for you',
  building: 'Writing report',
  reporting: 'Writing report',
  ready: 'Ready',
}

export function statusTone(status: string | null | undefined): StatusTone {
  return TONES[status ?? ''] ?? 'muted'
}

export function statusLabel(status: string | null | undefined): string {
  const s = status ?? 'unknown'
  const label = LABELS[s] ?? s.replace(/_/g, ' ')
  return label.charAt(0).toUpperCase() + label.slice(1)
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return ''
  const s = Math.round(seconds)
  if (s < 60) return `${s} s`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} min ${s % 60} s`
  return `${Math.floor(m / 60)} h ${m % 60} min`
}

export function formatTokens(n: number | null | undefined): string {
  if (n === null || n === undefined) return ''
  if (n < 1000) return `${n}`
  if (n < 1_000_000) return `${(n / 1000).toFixed(n < 10_000 ? 1 : 0)}k`
  return `${(n / 1_000_000).toFixed(1)}M`
}

/** "Today 14:02", "Yesterday", "22 Sep", for list columns. */
export function formatWhen(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const diff = Math.round((day(now) - day(d)) / 86_400_000)
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
  if (diff === 0) return `Today ${time}`
  if (diff === 1) return 'Yesterday'
  return d.toLocaleDateString([], { day: 'numeric', month: 'short' })
}
