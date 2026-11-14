// Judging the form answer by answer (spec 09): where an answer stands, and what
// each judging key does to it. The keys act as the answer's own buttons would,
// and only where that button is on offer; anything else is a no-op.
import type { Answer, WorksheetField } from './api'
import { tallyOf } from './words'

/** A text answer: no draft to start from, the draft untouched, taken as is, your edit, or set aside. */
export type AnswerMode = 'own' | 'draft' | 'accepted' | 'edited' | 'aside'

export function draftOf(f: WorksheetField): string | null {
  return typeof f.panelValue === 'string' && f.panelValue.trim() ? f.panelValue : null
}

export function answerMode(f: WorksheetField): AnswerMode {
  if (!draftOf(f)) return 'own'
  if (f.origin === 'panel') return f.confirmed ? 'accepted' : 'draft'
  return typeof f.value === 'string' && f.value.trim() ? 'edited' : 'aside'
}

export type JudgeAct = 'accept' | 'aside' | 'undo'
export type FieldBody = { value?: Answer | null; confirmed?: boolean }

/** The write a judging key makes on this answer, or null when its button is not on offer. */
export function judgeBody(f: WorksheetField, act: JudgeAct): FieldBody | null {
  if (f.kind === 'choice') {
    if (act === 'accept') return f.panelValue !== null && f.value !== f.panelValue ? { value: f.panelValue } : null
    if (act === 'undo') return f.value !== null ? { value: null } : null
    return null
  }
  if (f.kind !== 'text') return null
  const mode = answerMode(f)
  if (act === 'accept') return mode === 'draft' ? { confirmed: true } : null
  if (act === 'aside') return mode === 'draft' ? { value: '' } : null
  if (mode === 'accepted') return { confirmed: false }
  return mode === 'aside' ? { value: null } : null
}

/** What a judging key did, said once for a screen reader. */
export function judgeSaid(f: WorksheetField, act: JudgeAct, name: string): string {
  if (f.kind === 'choice') return act === 'accept' ? `${name}: the panel's ${tallyOf(f)} is your rating.` : `${name}: your rating is cleared.`
  if (act === 'accept') return `${name}: the draft is yours.`
  if (act === 'aside') return `${name}: the draft is set aside.`
  return answerMode(f) === 'accepted' ? `${name}: the draft is the panel's again.` : `${name}: the draft is back.`
}

export interface Basis {
  /** Seats whose points the answer's passages came through, in roster order. */
  seats: string[]
  /** Cited panel points the panel still disputes, by event id. */
  disputed: string[]
}

/** Where an answer's evidence came from: the seats it passed through and the points still in dispute. */
export function answerBasis(f: WorksheetField, speaker: (eventId: string) => string | null, cruxes: readonly string[]): Basis {
  const seats: string[] = []
  const disputed: string[] = []
  for (const c of f.citations) {
    if (!c.eventId) continue
    const who = speaker(c.eventId)
    if (who && !seats.includes(who)) seats.push(who)
    if (cruxes.includes(`claim:${c.eventId}`) && !disputed.includes(c.eventId)) disputed.push(c.eventId)
  }
  return { seats, disputed }
}
