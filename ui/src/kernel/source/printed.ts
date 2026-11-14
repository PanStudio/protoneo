// Words as a reader shows them beside the paper. Some styles set headings and
// captions in capitals, which shout on a screen and spell out in a screen
// reader: those are lowercased to be shown in small capitals, as the paper
// prints them (an acronym among them reads right so, and is not lost). A
// caption also drops the label the paper prints at its head ("Figure 2:",
// "Fig. 2.", "TABLE IV"), so it is not said twice beside the label.

export interface Printed {
  text: string
  /** Set in capitals in the paper: lowercased here, to be shown in small capitals. */
  caps: boolean
}

const ROMAN = /^[IVXLC]+$/
const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** The text, out of capitals when it is set in them, keeping its numerals. */
export function printed(text: string): Printed {
  if (/\p{Ll}/u.test(text) || !/\p{Lu}{3}/u.test(text)) return { text, caps: false }
  const lower = text
    .replace(/\b\p{Lu}{2,}\b/gu, (w) => (ROMAN.test(w) ? w : w.toLowerCase()))
    .replace(/(^|[.!?:]\s+)(\p{Ll})/gu, (_, at: string, c: string) => at + c.toUpperCase())
  return { text: lower, caps: true }
}

/**
 * Words as set, without the gaps a parser leaves around punctuation where a run
 * of italics or code ends: "campaign-level , not" reads "campaign-level, not",
 * "( acks=1 )" reads "(acks=1)". Only for showing: a quote is matched as given.
 * A comma between digits is left, as "28 , 558" may be a list or a thousand.
 */
export function readable(text: string): string {
  return text
    .replace(/(?<=\S) +([,;])(?=\s+\D|$)/g, '$1')
    .replace(/(?<=\S) +([)\]])/g, '$1')
    .replace(/([([]) +(?=\S)/g, '$1')
    .replace(/(?<=\p{L}) +([.:!?])(?=\s|$)/gu, '$1')
}

/** The caption past the label at its head, as printed; null when it is only the label again. */
export function captionBody(object: { label: string; caption?: string | null }): string | null {
  const raw = object.caption?.trim()
  if (!raw) return null
  const number = /\b([IVXLC]+|\d+[a-z]?)$/i.exec(object.label)?.[1]
  const head = number ? new RegExp(`^(?:fig(?:ure)?|tab(?:le)?|eq(?:uation)?|alg(?:orithm)?)\\.?\\s*${escape(number)}\\b\\s*[:.–—-]?\\s*`, 'i') : null
  return (head ? raw.replace(head, '') : raw) || null
}

/** The caption to show beside its label, out of capitals. */
export function captionOf(object: { label: string; caption?: string | null }): Printed | null {
  const text = captionBody(object)
  return text ? printed(readable(text)) : null
}

/** The label and its caption in one line, as printed, for a mark's name. */
export const captioned = (object: { label: string; caption?: string | null }) => {
  const text = captionBody(object)
  return text ? `${object.label}: ${readable(text)}` : object.label
}
