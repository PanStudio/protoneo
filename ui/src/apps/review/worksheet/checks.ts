// The review of the review (spec 09): what a careful chair would pencil in the
// margin before the review goes out. Answers with nothing in the paper behind
// them, boilerplate with no specifics, answers that contradict each other or
// your own rulings, and the lineup's judge's grounded findings. Hints, never
// blocks: each one goes away when the answer it is about changes.
import type { JudgeNote } from '../api'
import type { Worksheet, WorksheetField } from './api'
import { fieldSplit, sideValue } from './cruxes'
import { questionTitle, scaleOptions } from './words'

export type HintKind = 'ungrounded' | 'vague' | 'contradiction' | 'judge'

export interface Hint {
  id: string
  fieldId: string
  kind: HintKind
  major: boolean
  /** What is wrong, in a line. */
  title: string
  /** Why it matters and what to do about it. */
  detail: string
  /** The words of the answer it is about. */
  excerpt: string | null
  /** A passage of the paper to read: the judge's span label (s:134) and its words. */
  span: string | null
  quote: string | null
  /** Another answer it is at odds with, to go to. */
  other: string | null
  /** A disputed point it rests on, to go to. */
  claim: string | null
}

const norm = (s: string) => s.replace(/\s+/g, ' ').trim().toLowerCase()
const textOf = (f: WorksheetField) => (typeof f.value === 'string' && f.value.trim() ? f.value : null)
const draftText = (f: WorksheetField) => (typeof f.panelValue === 'string' ? f.panelValue : '')
const name = (f: WorksheetField) => questionTitle(f.question)
const clip = (s: string, n = 140) => (s.length > n ? `${s.slice(0, n).trimEnd()}…` : s)

/** An answer's sentences, without list markers: a list item or a line is a sentence too. */
export function sentences(text: string): string[] {
  return text
    .split(/\n+/)
    .flatMap((line) => line.split(/(?<=[.!?])\s+(?=[A-Z“"(])/))
    .map((s) => s.replace(/^\s*(?:[-*•]|\d+[.)]|\(?[a-z]\))\s+/, '').trim())
    .filter((s) => s.length > 0)
}

// Phrases every review could say about every paper.
const STOCK: [RegExp, string][] = [
  [/\b(?:is|was|are) (?:very |generally |overall |mostly |quite )?(?:well[- ]written|clearly written|easy to (?:read|follow))\b/i, 'well written'],
  [/\b(?:more|additional|further) (?:experiments|evaluations?|baselines|comparisons|analysis|ablations?) (?:(?:are|is|would be|were) )?(?:needed|required|necessary|welcome)\b/i, 'more experiments needed'],
  [/\bneeds? (?:more|additional|further) (?:experiments|evaluations?|baselines|comparisons|analysis|ablations?)\b/i, 'more experiments needed'],
  [/\b(?:should|could|must) (?:include|add|have|provide) (?:more|additional|further) (?:experiments|evaluations?|baselines|comparisons|analysis)\b/i, 'more experiments needed'],
  [/\b(?:the )?related work (?:section )?(?:is|seems|looks) (?:incomplete|missing|limited|insufficient|thin)\b/i, 'related work is incomplete'],
  [/\bmissing (?:some |important |relevant )?related work\b/i, 'related work is incomplete'],
  [/\b(?:limited|lacks?|lack of|little) novelty\b|\bnovelty is (?:limited|incremental|unclear|low)\b/i, 'limited novelty'],
  [/\b(?:the )?(?:writing|presentation|clarity|exposition) (?:could|can|should|needs to) be improved\b/i, 'writing could be improved'],
  [/\b(?:some|several|a few|many|minor) typos\b/i, 'some typos'],
  [/\b(?:evaluation|experiments?|results) (?:is|are|seems?) (?:weak|limited|insufficient|not convincing|unconvincing)\b/i, 'the evaluation is weak'],
  [/\b(?:not|in)sufficient(?:ly)? (?:detail(?:s|ed)?|experiments|evaluation)\b|\bnot enough (?:detail|details|experiments|evaluation)\b/i, 'not enough detail'],
  [/\b(?:an? )?interesting (?:idea|paper|work|problem|approach|topic|direction)\b/i, 'an interesting idea'],
]

// What makes a sentence specific: a number, a place in the paper, a quote, a
// name, an example. Any of these and the stock phrase has something behind it.
const SPECIFIC = [
  /\d/,
  // "Figure 3", "Sec. 4", "Appendix B": the word, then a number or a capital.
  /\b(?:[Ff]ig(?:ure)?s?|[Tt]ables?|[Ss]ec(?:tion)?s?|[Ee]qs?|[Ee]quations?|[Aa]lg(?:orithm)?s?|[Aa]ppendix|[Ll]ines?|[Pp]ages?|[Tt]heorems?|[Ll]emmas?)\b\.?\s*(?:\d|[A-Z]\b|[IVX]+\b)/,
  /§/,
  /[“"][^”"]{3,}[”"]/,
  /\b(?:e\.g\.|i\.e\.|for example|for instance|such as|namely|specifically|in particular)/i,
  /\[\d+\]|\bet al\./,
  /\b[A-Z][a-z]+[A-Z]\w*\b|\b[A-Z]{2,}\w*\b/,
  /:\s*\S+(?:\s+\S+){2,}/,
]
const specific = (s: string) => SPECIFIC.some((r) => r.test(s))
const LOCATOR = SPECIFIC[1]!

/** Stock sentences of an answer with nothing specific in them. */
export function vagueSentences(text: string): { sentence: string; phrase: string }[] {
  const out: { sentence: string; phrase: string }[] = []
  for (const s of sentences(text)) {
    const hit = STOCK.find(([r]) => r.test(s))
    if (hit && !specific(s.replace(hit[0], ''))) out.push({ sentence: s, phrase: hit[1] })
  }
  return out
}

const SEVERE = /\b(?:fatal|fundamental(?:ly)? (?:flawed|flaw)|invalidates?|critical (?:flaw|error|issue|problem)|incorrect|is wrong|are wrong|contradict(?:s|ed|ion|ory)?|unsound|not reproducible|cannot be reproduced)\b/i
const MERIT = /\boverall\b|\bmerit\b|\brecommend|\bscore\b|\bdecision\b/i
const SOUND = /\bsound|\bcorrect|\bvalid|\brigou?r|\btechnical quality/i
const WEAK = /\bweakness|\breasons? (?:to|for) reject|\bcons\b|\blimitations?\b|\bconcerns?\b/i

/** Where a rating sits on its scale, from 0 (the bottom) to 1 (the top); null when unset. */
export function position(f: WorksheetField): number | null {
  if (f.kind !== 'choice' || f.value === null || f.options.length < 2) return null
  const i = f.options.indexOf(f.value as string)
  return i < 0 ? null : i / (f.options.length - 1)
}

const scoreSaid = (f: WorksheetField) => {
  const o = scaleOptions(f.options).find((x) => x.option === f.value)
  return o ? `${o.value} · ${o.label.length > 28 ? clip(o.label, 28) : o.label}` : String(f.value)
}

function hint(fieldId: string, kind: HintKind, n: string, rest: Partial<Hint> & Pick<Hint, 'title' | 'detail'>): Hint {
  return { id: `${kind}:${fieldId}:${n}`, fieldId, kind, major: false, excerpt: null, span: null, quote: null, other: null, claim: null, ...rest }
}

function ungrounded(f: WorksheetField): Hint | null {
  const text = textOf(f)
  if (f.kind !== 'text' || !text || text.length < 160) return null
  if (f.citations.some((c) => c.status === 'verified' || c.status === 'partially_verified')) return null
  if (sentences(text).some((s) => LOCATOR.test(s))) return null
  return hint(f.fieldId, 'ungrounded', '0', {
    title: 'Nothing in the paper behind this answer',
    detail: 'No passage of the paper backs it and it names no section, figure or table. Say where each point comes from, so the authors can find it.',
  })
}

// A sentence the judge already flagged needs no second note.
function vague(f: WorksheetField, judged: string[]): Hint[] {
  const text = f.kind === 'text' ? textOf(f) : null
  if (!text) return []
  return vagueSentences(text)
    .filter((v) => !judged.some((e) => norm(v.sentence).includes(e) || e.includes(norm(v.sentence))))
    .map((v, i) => hint(f.fieldId, 'vague', String(i), {
      title: `“${v.phrase[0]!.toUpperCase()}${v.phrase.slice(1)}”, but which part?`,
      detail: 'Any review could say this of any paper. Name the experiment, section or claim you mean, or cut it.',
      excerpt: v.sentence,
    }))
}

function contradictions(sheet: Worksheet): Hint[] {
  const out: Hint[] = []
  const rated = sheet.fields.filter((f) => f.kind === 'choice' && f.criterionId)
  const merit = rated.find((f) => MERIT.test(f.criterionId ?? '') || MERIT.test(f.question))
  const weak = sheet.fields.find((f) => f.kind === 'text' && WEAK.test(f.question))
  const p = merit ? position(merit) : null
  if (merit && p !== null) {
    for (const f of rated) {
      const q = position(f)
      if (f === merit || q === null) continue
      if (SOUND.test(`${f.criterionId} ${f.question}`) && p >= 0.75 && q <= 0.25) {
        out.push(hint(merit.fieldId, 'contradiction', f.fieldId, {
          major: true,
          title: `You would accept a paper you rate ${scoreSaid(f)} on ${name(f)}`,
          detail: `Your overall score is ${scoreSaid(merit)}. A paper you find unsound is hard to accept; raise one or lower the other, or say why in your comments.`,
          other: f.fieldId,
        }))
      } else if (Math.abs(p - q) >= 0.75) {
        out.push(hint(merit.fieldId, 'contradiction', f.fieldId, {
          title: `Your overall score and ${name(f)} are far apart`,
          detail: `${scoreSaid(merit)} overall, ${scoreSaid(f)} on ${name(f)}. If both stand, say in your comments what outweighs it.`,
          other: f.fieldId,
        }))
      }
    }
    const said = weak ? textOf(weak) : null
    const severe = said ? sentences(said).find((s) => SEVERE.test(s)) : undefined
    if (weak && p >= 0.75 && severe) {
      out.push(hint(merit.fieldId, 'contradiction', weak.fieldId, {
        major: true,
        title: `An accept, yet your ${name(weak).toLowerCase()} name a flaw`,
        detail: `Your overall score is ${scoreSaid(merit)}, while ${name(weak)} says what follows. Soften one or the other.`,
        excerpt: severe,
        other: weak.fieldId,
      }))
    }
    if (weak && p <= 0.25 && (said ?? '').length < 80) {
      out.push(hint(merit.fieldId, 'contradiction', `${weak.fieldId}-empty`, {
        title: 'A reject with no weaknesses to show for it',
        detail: `Your overall score is ${scoreSaid(merit)}, but ${name(weak)} is ${said ? 'a line' : 'empty'}. The authors need the reasons.`,
        other: weak.fieldId,
      }))
    }
  }
  // Your own rulings: a score you moved off the side you took, an answer that cites a point you ruled falls.
  for (const f of rated) {
    const ruling = sheet.rulings[`criterion:${f.criterionId}`]
    const split = fieldSplit(f)
    if (!ruling || !split || f.value === null || (ruling.side !== 'higher' && ruling.side !== 'lower')) continue
    const want = sideValue(split, ruling.side)
    if (want !== null && want !== f.value) {
      out.push(hint(f.fieldId, 'contradiction', 'ruling', {
        title: `You ruled with the ${ruling.side} score, but yours is now ${scoreSaid(f)}`,
        detail: `The ${ruling.side} camp gave ${(ruling.side === 'higher' ? split.high : split.low).label}. Rule again, or set the score back.`,
      }))
    }
  }
  for (const f of sheet.fields) {
    if (f.kind !== 'text' || !textOf(f)) continue
    const fell = [...new Set(f.citations.map((c) => c.eventId).filter((id): id is string => !!id && sheet.rulings[`claim:${id}`]?.side === 'falls'))]
    for (const id of fell) {
      out.push(hint(f.fieldId, 'contradiction', `claim-${id}`, {
        major: true,
        title: 'This answer rests on a point you ruled falls',
        detail: 'It cites a point of the panel you ruled does not hold. Drop what depends on it, or rule again.',
        claim: id,
      }))
    }
  }
  return out
}

const JUDGE_TITLES: Record<string, string> = {
  factual_error: 'The judge reads the paper differently',
  unsupported: 'The judge finds nothing in the paper for this',
  overclaim: 'The judge thinks this overstates it',
  boilerplate: 'The judge calls this boilerplate',
  panel_leak: 'This reads like the panel, not you',
  score_mismatch: 'The judge would score it differently',
  missed_issue: 'The judge thinks the review misses this',
  redundant: 'The judge says this repeats itself',
}

/** The judge's findings still standing: on the answer whose words they quote, or on the rating they name. */
function judgeHints(sheet: Worksheet, notes: readonly JudgeNote[]): Hint[] {
  const out: Hint[] = []
  notes.forEach((n, i) => {
    const ex = norm(n.excerpt)
    let f: WorksheetField | undefined
    if (n.type === 'score_mismatch') {
      // "Overall merit: Weak reject" names the rating; it stands while the score is still the panel's.
      f = sheet.fields.find((x) => x.kind === 'choice' && ex.startsWith(norm(name(x))))
      if (f && f.value !== null && f.value !== f.panelValue) return
    } else if (ex) {
      f = sheet.fields.find((x) => x.kind === 'text' && norm(textOf(x) ?? '').includes(ex))
      // Not in any answer now: you rewrote the words it was about.
      if (!f && sheet.fields.some((x) => norm(draftText(x)).includes(ex))) return
    }
    if (!f && n.type === 'missed_issue') {
      const sec = norm(n.section)
      f = sheet.fields.find((x) => x.kind === 'text' && sec && (norm(name(x)).includes(sec) || sec.includes(norm(name(x)))))
    }
    if (!f) return
    out.push(hint(f.fieldId, 'judge', String(i), {
      major: n.severity === 'major',
      title: JUDGE_TITLES[n.type] ?? 'The judge flags this',
      detail: n.explanation,
      excerpt: n.type === 'score_mismatch' || n.type === 'missed_issue' ? null : n.excerpt,
      span: n.span || null,
      quote: n.quote || null,
    }))
  })
  return out
}

/** Every hint on the review as it stands, keyed by answer in the form's order, the major ones first. */
export function reviewChecks(sheet: Worksheet, judged: readonly JudgeNote[] = []): Map<string, Hint[]> {
  const fromJudge = judgeHints(sheet, judged)
  const said = fromJudge.flatMap((h) => (h.excerpt ? [norm(h.excerpt)] : []))
  const all = [
    ...fromJudge,
    ...contradictions(sheet),
    ...sheet.fields.flatMap((f) => [ungrounded(f), ...vague(f, said)].filter((h): h is Hint => !!h)),
  ]
  const out = new Map<string, Hint[]>()
  for (const h of all) out.set(h.fieldId, [...(out.get(h.fieldId) ?? []), h])
  for (const list of out.values()) list.sort((a, b) => Number(b.major) - Number(a.major))
  const at = new Map(sheet.fields.map((f, i) => [f.fieldId, i]))
  return new Map([...out].sort(([a], [b]) => (at.get(a) ?? Infinity) - (at.get(b) ?? Infinity)))
}

/** How many hints are still pencilled on the review. */
export const hintCount = (hints: Map<string, Hint[]>) => [...hints.values()].reduce((n, l) => n + l.length, 0)
