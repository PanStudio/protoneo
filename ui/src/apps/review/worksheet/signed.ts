// What your signature covers (spec 09, sign-off): how each answer became yours,
// the scores you give against the panel's, and the signed review as a file you
// keep. The counts read the sheet the way the backend's approval does.
import { formatWhen } from '../../../kernel/ui/status'
import type { Answer, Ruling, Side, VerifyItem, Worksheet, WorksheetField } from './api'
import { committeeOnly, questionTitle, scaleOptions, tallyOf, type ScaleOption } from './words'

export interface Coverage {
  /** Drafts you took as the panel wrote them. */
  accepted: number
  edited: number
  /** Answers with no draft that you wrote yourself. */
  written: number
  /** Ratings and confirmations you set. */
  rated: number
}

const filled = (v: Answer | null) => v !== null && (typeof v !== 'string' || v.trim() !== '')

export function coverage(sheet: Worksheet): Coverage {
  const out: Coverage = { accepted: 0, edited: 0, written: 0, rated: 0 }
  for (const f of sheet.fields) {
    if (!f.confirmed || !filled(f.value)) continue
    if (f.kind !== 'text') out.rated += 1
    else if (f.origin === 'panel') out.accepted += 1
    else if (typeof f.panelValue === 'string' && f.panelValue.trim()) out.edited += 1
    else out.written += 1
  }
  return out
}

export interface Score {
  fieldId: string
  name: string
  /** The form's options, bottom to top. */
  scale: ScaleOption[]
  yours: number | null
  /** The panel's answer: its median, or its majority on a yes or no. */
  median: number | null
}

/** Every rating of the paper: where yours sits on its scale and where the panel's
 * answer does. A choice the panel does not rate, such as your expertise, is about
 * you, not the paper, so it is not a score. */
export function finalScores(sheet: Worksheet): Score[] {
  return sheet.fields
    .filter((f) => f.kind === 'choice' && f.criterionId !== null)
    .map((f) => {
      const scale = scaleOptions(f.options)
      const at = (v: Answer | null) => (v === null ? null : scale.findIndex((o) => o.option === v))
      const yours = f.confirmed ? at(f.value) : null
      const median = at(f.panelValue)
      return { fieldId: f.fieldId, name: questionTitle(f.question), scale, yours: yours === -1 ? null : yours, median: median === -1 ? null : median }
    })
}

export const optionSaid = (o: ScaleOption | undefined) => (o ? (o.label.length > 28 ? String(o.value) : `${o.value} · ${o.label}`) : '')

/** Your rulings in the order you met them: a split score where its question
 * sits on the form, then the disputed points as the agenda raised them. */
export function orderedRulings(sheet: Worksheet): [string, Ruling][] {
  const rank = (id: string): number => {
    const [kind, target] = id.split(/:(.*)/s)
    const at = kind === 'criterion' ? sheet.fields.findIndex((f) => f.criterionId === target) : -1
    if (at >= 0) return at
    const raised = sheet.cruxes.indexOf(id)
    return sheet.fields.length + (raised >= 0 ? raised : sheet.cruxes.length)
  }
  return Object.entries(sheet.rulings).sort(([a], [b]) => rank(a) - rank(b))
}

export interface RulingLine {
  title: string
  side: Side
  /** The score the side gave, on a rating. */
  score: string | null
  note: string
}

const SIDE: Record<Side, string> = {
  higher: 'with the higher score',
  lower: 'with the lower score',
  neither: 'with neither side',
  holds: 'the point holds',
  falls: 'the point falls',
}

function answerText(f: WorksheetField): string {
  if (f.kind === 'confirm') return f.value === true ? 'Confirmed.' : 'Not confirmed.'
  if (f.kind === 'choice') {
    const o = scaleOptions(f.options).find((x) => x.option === f.value)
    const med = scaleOptions(f.options).find((x) => x.option === f.panelValue)
    const said = o ? `**${o.value}. ${o.label}**` : `**${String(f.value)}**`
    return med && med !== o ? `${said} (the panel's ${tallyOf(f)}: ${med.value}. ${med.label})` : said
  }
  return String(f.value).trim()
}

/** The signed review as Markdown: your answers, your rulings, and what you did and did not verify. */
export function signedReview(input: {
  title: string
  signedAt: string
  sheet: Worksheet
  rulings: RulingLine[]
  items: readonly VerifyItem[]
}): string {
  const { sheet } = input
  const c = coverage(sheet)
  const out = [
    `# Signed review: ${input.title}`,
    '',
    `Signed ${input.signedAt}. Of the answers, ${c.accepted} are the panel's draft as written, ${c.edited} you edited, ${c.written} you wrote, and ${c.rated} are ratings or confirmations you set.`,
  ]
  for (const f of sheet.fields) {
    if (!f.confirmed || !filled(f.value)) continue
    out.push('', `## ${questionTitle(f.question)}${committeeOnly(f.question) ? ' (committee only)' : ''}`, '', answerText(f))
  }
  if (input.rulings.length) {
    out.push('', "## Your rulings on the panel's splits", '')
    for (const r of input.rulings) out.push(`- ${r.title}: ${SIDE[r.side]}${r.score ? ` (${r.score})` : ''}.${r.note ? ` ${r.note}` : ''}`)
  }
  if (input.items.length) {
    out.push('', '## Verify yourself', '')
    for (const i of input.items) out.push(`- [${sheet.checked.includes(i.itemId) ? 'x' : ' '}] ${i.title}: ${i.detail}`)
  }
  out.push('', '---', '', 'Drafted with a ProtoNeo panel. The reviewer read, judged and signed every answer above.', '')
  return out.join('\n')
}

/** When you signed, said inside a sentence: "today at 20:37", "yesterday", "on 12 Nov". */
export function whenSaid(iso: string, now: Date = new Date()): string {
  const said = formatWhen(iso, now)
  if (said.startsWith('Today ')) return `today at ${said.slice(6)}`
  if (said === 'Yesterday') return 'yesterday'
  return said === iso ? said : `on ${said}`
}

/**
 * Where the signature stands, as `[status, label]`: the last step is yours (ink)
 * until it covers the answers as they are. With no venue form the signature is
 * the export, so it reads "Signed" rather than "Exported".
 */
export function signatureStatus(sheet: Pick<Worksheet, 'status' | 'packetKey' | 'missing' | 'approval'> & Partial<Pick<Worksheet, 'export'>>): [string, string] {
  const approval = sheet.approval
  if (sheet.status === 'exported' && sheet.packetKey && (!approval || approval.current)) return ['completed', 'Exported']
  // The file you exported no longer holds your answers: export it again before you upload it.
  if (sheet.export && !sheet.export.current && sheet.packetKey && !sheet.missing.length) return ['awaiting_human', 'Changed since export']
  if (approval?.current) return ['completed', 'Signed']
  if (sheet.missing.length) return ['draft', 'Draft']
  return ['awaiting_human', approval ? 'Changed since you signed' : 'Ready to sign']
}

/** A file name from the paper's title: lower case, hyphens, at most 60 characters and whole words. */
export function fileStem(title: string): string {
  const stem = title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
  if (stem.length <= 60) return stem || 'review'
  const cut = stem.slice(0, 61)
  return cut.slice(0, cut.lastIndexOf('-') > 0 ? cut.lastIndexOf('-') : 60)
}
