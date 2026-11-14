// Questions worth putting to a paper, each with why and the passage it hangs on.
// A desk adds its own from the review in hand (where the panel split, a claim
// with thin support); the room adds the sections the review leans on that the
// reader has not read; a few questions a careful reviewer puts to any paper
// close the list. A lead that hangs on a passage sends it with the question, so
// the reader reads it first and the answer cites it.
//
// What a lead is lives here, with a desk's own, which a desk reads at first
// paint; the room's own, which only Ask lists, are in ./roomLeads.
import type { InjectionKey, Ref } from 'vue'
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
