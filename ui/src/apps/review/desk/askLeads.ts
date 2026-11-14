// The review's own questions for the paper: a split in the panel, in the words
// of a panelist's question when one was put or else as what would settle it,
// and what backs the claims the claims map finds thinly supported. Each hangs on
// the passages it is about, so the reader reads those first.
import { clip, firstSentence, type AskLead } from '../../../kernel/reading/leads'
import type { ClaimsMap } from './claimsMap'
import type { DeskCrux } from './layers'

const SPANS = 12

export interface DeskLeadInputs {
  map: ClaimsMap | null
  cruxes: readonly DeskCrux[]
  pageOf: (spanId: string) => number | null
}

const at = (page: number | null) => (page === null ? '' : ` · p. ${page}`)

// Significant digits: a setting is most often round (500 ms, 5 s) and a measured
// result is not (62%, 67.33), so a bare number to ask after is the most precise one.
const digits = (n: string) => (/\d[\d,.]*/.exec(n)?.[0] ?? '').replace(/[,.]/g, '').replace(/^0+/, '').replace(/0+$/, '').length
const pointed = (missing: readonly string[]) => missing.reduce<string | undefined>((best, n) => (best === undefined || digits(n) > digits(best) ? n : best), undefined)

// Verbs a resolution starts with when it says what to do, which the paper can be asked.
const DO = new Set(
  ('add analyse analyze assess benchmark bound characterize check clarify compare confirm correct define demonstrate describe '
    + 'determine discuss distinguish document establish evaluate explain give identify include justify list measure narrow '
    + 'present provide qualify quantify reconcile release replicate report reproduce rerun run separate show specify state test tune verify').split(' '),
)

/** What would settle a split, put as something to ask the paper; null when it only reports the panel. */
export function askable(settle: string): string | null {
  const s = firstSentence(settle).replace(/^(?:the )?authors (?:should|must|need to|could) /i, '')
  if (DO.has(s.split(/[\s,]/)[0]!.toLowerCase())) return s[0]!.toUpperCase() + s.slice(1)
  const would = /^(.{12,}?) would (?:help )?(?:show|determine|establish|clarify|settle|resolve|indicate|reveal|demonstrate|answer)\b/.exec(s)
  return would ? `Does the paper report ${would[1]![0]!.toLowerCase()}${would[1]!.slice(1)}?` : null
}

export function deskLeads({ map, cruxes, pageOf }: DeskLeadInputs): AskLead[] {
  const out: AskLead[] = []
  // A split over the paper's own words, put to the paper: first the splits a
  // panelist asked about, in the question's words, then what would settle one.
  const splits = cruxes
    .map((c) => ({ c, ask: c.spanIds.length ? (c.asked ?? (c.settle ? askable(c.settle) : null)) : null }))
    .filter((x): x is { c: DeskCrux; ask: string } => !!x.ask)
    .sort((a, b) => Number(!!b.c.asked) - Number(!!a.c.asked) || b.c.spanIds.length - a.c.spanIds.length)
    .filter((x, i, all) => all.findIndex((y) => y.ask === x.ask) === i)
    .slice(0, 2)
  for (const { c, ask } of splits) {
    const page = pageOf(c.spanIds[0]!)
    out.push({
      title: clip(ask, 96),
      question: `${ask} Answer from the paper alone, quoting it, and say plainly what it does not settle. The panel's dispute: ${c.text}`,
      why: `${c.asked ? 'A panelist’s question in a split' : 'Would settle a split in the panel'}${at(page)}`,
      about: { spanIds: c.spanIds.slice(0, SPANS), quote: null, page },
    })
  }
  // The claims the map finds unsupported, then thin: what in the paper backs them.
  const rank = { open: 0, thin: 1, held: 2 } as const
  const weak = [...(map?.contributions ?? []), ...(map?.claims ?? [])]
    .filter((c) => c.spanId && c.support !== 'held')
    .sort((a, b) => rank[a.support] - rank[b.support])
    .slice(0, 2)
  for (const c of weak) {
    const label = clip(c.label, 64)
    const about = { spanIds: [c.spanId!], quote: c.held ? c.quote : null, page: c.page }
    const number = pointed(c.missing)
    out.push(
      number
        ? {
            title: `Where does ${number} in “${label}” come from?`,
            question: `Where does ${number} in “${c.label}” come from? Quote the result in the paper that reports it, or say that none does.`,
            why: `No result behind the claim holds it${at(c.page)}`,
            about,
          }
        : {
            title: `What backs “${label}”?`,
            question: `What backs “${c.label}”? Quote the results in the paper that support this claim, and say where the support is thin or missing.`,
            why: `${c.support === 'open' ? 'Unsupported' : 'Thin'} in the claims map${at(c.page)}`,
            about,
          },
    )
  }
  return out
}
