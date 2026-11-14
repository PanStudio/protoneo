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
  awaiting_human: 'Waiting on you',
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
  // A whole minute or hour reads as one: "6 min", not "6 min 0 s".
  if (m < 60) return s % 60 ? `${m} min ${s % 60} s` : `${m} min`
  return m % 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m / 60} h`
}

export function formatTokens(n: number | null | undefined): string {
  if (n === null || n === undefined) return ''
  if (n < 1000) return `${n}`
  if (n < 1_000_000) return `${(n / 1000).toFixed(n < 10_000 ? 1 : 0)}k`
  return `${(n / 1_000_000).toFixed(1)}M`
}

/**
 * Why a file could not be read, as a sentence. The server stores the parser's
 * exception as 'ConversionError: Input document /tmp/…/upload0.pdf is not valid.';
 * the class and the server's temp path are for the log.
 */
export function parseTrouble(error: string | null | undefined): string {
  const said = (error ?? '')
    .trim()
    .split(/\r?\n/)[0]!
    .replace(/^[A-Za-z_][\w.]*:\s+(?=\S)/, '')
    .replace(/^Input document \S+ is not valid\.?$/i, 'The file is not a valid document, or it is damaged.')
    .replace(/(?<=^|\s)(?:\/[\w.-]+)+\/([\w.-]+)/g, '$1')
    .trim()
  if (!said) return 'The parser stopped without saying why.'
  return `${said.charAt(0).toUpperCase()}${said.slice(1)}${/[.!?]$/.test(said) ? '' : '.'}`
}

// toLocale*String with options builds a formatter on every call; a list column calls it per row.
let clockFormat: Intl.DateTimeFormat | undefined
let dayFormat: Intl.DateTimeFormat | undefined

/** "14:02", in the reader's own clock. */
export function clockOf(d: Date): string {
  return (clockFormat ??= new Intl.DateTimeFormat([], { hour: '2-digit', minute: '2-digit', hour12: false })).format(d)
}

/** "Today 14:02", "Yesterday", "22 Sep", for list columns. */
export function formatWhen(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const diff = Math.round((day(now) - day(d)) / 86_400_000)
  if (diff === 0) return `Today ${clockOf(d)}`
  if (diff === 1) return 'Yesterday'
  return (dayFormat ??= new Intl.DateTimeFormat([], { day: 'numeric', month: 'short' })).format(d)
}
