// Questions worth putting to a paper, each with why and the passage it hangs on.
// A desk adds its own from the review in hand (where the panel split, a claim
// with thin support); the room adds the sections the review leans on that the
// reader has not read; a few questions a careful reviewer puts to any paper
// close the list. A lead that hangs on a passage sends it with the question, so
// the reader reads it first and the answer cites it.
import type { InjectionKey, Ref } from 'vue'
import type { Spent } from './clock'
import { citesBySection, stateOf, type Sections } from './sections'
import type { Passage } from './types'

export interface AskLead {
  /** The question as its row puts it; the question starts with it, so it titles the conversation too. */
  title: string
  /** What the reader is asked. */
  question: string
  /** Why it is worth asking, in a few words; empty for the questions any paper gets. */
  why: string
  /** The passage it hangs on, or null for the whole paper. */
  about: Passage | null
}

/** A desk's own leads, from the review in hand. */
export const ASK_LEADS: InjectionKey<Ref<readonly AskLead[]>> = Symbol('ask-leads')

/** Spans a lead sends at most: enough for the reader to find its feet in a section. */
const SECTION_SPANS = 12

/** `text` cut to `n` characters at a word, with an ellipsis when cut. */
export function clip(text: string, n: number): string {
  const t = text.replace(/\s+/g, ' ').trim()
  if (t.length <= n) return t
  const cut = t.slice(0, n - 1)
  const at = cut.lastIndexOf(' ')
  return `${(at > n * 0.6 ? cut.slice(0, at) : cut).replace(/[\s,;:.]+$/, '')}…`
}

/** The first sentence of `text`. */
export function firstSentence(text: string): string {
  const t = text.replace(/\s+/g, ' ').trim()
  return t.split(/(?<=[.?!;])\s+(?=[A-Z])/)[0]!.replace(/;$/, '.')
}

/** What a careful reviewer asks of any paper. */
export function probes(noun: string): AskLead[] {
  const lead = (title: string, rest: string): AskLead => ({ title, question: `${title} ${rest}`, why: '', about: null })
  return [
    lead('What baseline is missing?', `Say which baselines and ablations the ${noun} compares against, quoting it, and which a careful reviewer would still expect.`),
    lead('Is the setup reproducible?', `Go through data, code, settings, seeds and compute: quote what the ${noun} states and name what it leaves out.`),
    lead('Which results rest on a single run?', `Say which rest on one run, dataset or setting, and whether the ${noun} reports variance or significance, quoting it.`),
    lead(`What does the ${noun} admit it cannot show?`, 'Quote the limitations and threats to validity it states.'),
  ]
}

/** The sections the review leans on that the reader has not read yet, the most cited first. */
export function unreadLeads(sections: Sections | null, spent: Spent, relied: ReadonlyMap<string, number> | null | undefined, n = 2): AskLead[] {
  if (!sections || !relied?.size) return []
  const cites = citesBySection(sections, relied)
  const spans = new Map<string, string[]>()
  for (const [span, head] of sections.of) {
    const list = spans.get(head) ?? spans.set(head, []).get(head)!
    if (list.length < SECTION_SPANS) list.push(span)
  }
  return sections.list
    .map((s) => ({ s, cites: cites.get(s.spanId) ?? 0, state: stateOf(spent.sections[s.spanId] ?? 0, s.words) }))
    .filter((r) => r.cites && r.state !== 'read')
    .sort((a, b) => b.cites - a.cites)
    .slice(0, n)
    .map(({ s, cites: c, state }) => {
      const title = `What does “${clip(s.title, 60)}” establish?`
      return {
        title,
        question: `${title} Say what this section shows that the rest relies on, quoting it.`,
        why: `${state === 'skimmed' ? 'Skimmed' : 'Not read yet'} · the review cites it ${c}×`,
        about: { spanIds: spans.get(s.spanId) ?? [s.spanId], quote: null, page: s.page },
      }
    })
}

/** The leads not yet asked in this conversation. */
export function unasked(leads: readonly AskLead[], asked: ReadonlySet<string>): AskLead[] {
  const seen = new Set<string>()
  return leads.filter((l) => !asked.has(l.question) && !seen.has(l.title) && seen.add(l.title))
}
