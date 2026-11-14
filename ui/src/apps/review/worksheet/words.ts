// A venue's form repeats itself: the question carries "(required)" beside the
// form's own flag, and the instructions open by saying the question again.
import type { WorksheetField } from './api'

/** The question without a trailing "(required)" or "(optional)"; the card says which beside it. */
export function questionTitle(question: string): string {
  return question.replace(/\s*\((?:required|optional)\)\s*$/i, '').trim() || question
}

/** A question only the committee reads: the authors never see its answer. */
export const committeeOnly = (question: string) => /\b(committee|confidential|chairs?|pc only)\b/i.test(question)

/** The instructions without the question said again at their start. */
export function questionHint(question: string, instructions: string | null | undefined): string {
  const text = (instructions ?? '').trim()
  const title = questionTitle(question)
  if (!title || text.length <= title.length || text.slice(0, title.length).toLowerCase() !== title.toLowerCase()) return text
  const rest = text.slice(title.length)
  // "Reasons to Accepted papers…" is not a repeat: the title must end on a word boundary.
  if (/^\w/.test(rest)) return text
  return rest.replace(/^\s*(?:\((?:required|optional)\))?[\s:.–—-]*/i, '')
}

export interface ScaleOption {
  /** What the scale shows big: the form's own number, or a short word. */
  value: number | string
  /** The option's words, without the number and in sentence case. */
  label: string
  /** The whole option as the form wrote it. */
  option: string
}

const sentence = (s: string) => (/[a-z]/.test(s) ? s : s.charAt(0) + s.slice(1).toLowerCase())

/** A form's options as a scale: "3. BORDERLINE:  This paper…" reads as 3, "Borderline". */
export function scaleOptions(options: readonly string[]): ScaleOption[] {
  const parsed = options.map((option, i) => {
    const numbered = /^\s*(\d+)\.\s*(.*)$/s.exec(option)
    if (numbered) {
      const rest = numbered[2]!.trim()
      const head = /^([^:]{1,32}):\s*(.*)$/s.exec(rest)
      return { value: Number(numbered[1]), label: head ? sentence(head[1]!.trim()) : rest, option }
    }
    const word = /^([^\s(]{1,12})\s*\((.+)\)\s*$/s.exec(option)
    if (word) return { value: word[1]!, label: word[2]!.trim(), option }
    return { value: i + 1, label: option.trim(), option }
  })
  // Two options must never share a value, or the scale cannot tell them apart.
  const unique = new Set(parsed.map((o) => o.value)).size === parsed.length
  return unique ? parsed : options.map((option, i) => ({ value: i + 1, label: option.trim(), option }))
}

/**
 * How the panel reached its answer on a rating, as the run's decision rule does: the
 * median on an ordered scale (the backend sends its spread then), else the majority.
 * Without a spread, a scale the form numbers throughout is still taken as ordered.
 */
export function tallyOf(f: Pick<WorksheetField, 'panelSpread' | 'options'>): 'median' | 'majority' {
  if (f.panelSpread !== null) return 'median'
  const scale = scaleOptions(f.options)
  return scale.length && scale.every((o) => typeof o.value === 'number') ? 'median' : 'majority'
}
