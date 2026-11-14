// The room's own leads, which only Ask lists: a few questions a careful reviewer
// puts to any paper, and the sections the review leans on that the reader has not
// read. A desk's leads and what a lead is are in ./leads, which a desk reads at
// first paint.
import type { Spent } from './clock'
import { clip, type AskLead } from './leads'
import { citesBySection, stateOf, type Sections } from './sections'

/** Spans a lead sends at most: enough for the reader to find its feet in a section. */
const SECTION_SPANS = 12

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
