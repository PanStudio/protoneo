import { describe, expect, it } from 'vitest'
import type { Participant } from '../run/adapters'
import type { Span } from '../source/adapters'
import { chairOf, clipWords, holdsQuote, outgoingCitations, shownQuote } from './send'
import type { Note } from './types'

const span = (seq: number, text: string): Span => ({ spanId: `src:${seq}`, seq, kind: 'text', text, locator: { page: 1 } }) as Span
const note = (anchor: Partial<Note['anchor']>): Note =>
  ({ note_id: 'n1', source_id: 'src', body: 'b', created_at: '', updated_at: '', anchor: { span_ids: [], ...anchor } }) as Note
const who = (role: string, kind: string, capabilities: string[] = []): Participant =>
  ({ participantId: role, role, kind, model: null, capabilities }) as Participant

describe('clipWords', () => {
  it('collapses spacing and cuts at a word, counting code points', () => {
    expect(clipWords('one  two\nthree', 20)).toBe('one two three')
    expect(clipWords('one two three', 9)).toBe('one two')
    expect(clipWords('🙂🙂 abc', 4)).toBe('🙂🙂')
  })
})

describe('holdsQuote', () => {
  const text = 'We find that the “model” fails—often—on long inputs.'

  it('matches across typography and edge punctuation', () => {
    expect(holdsQuote('"the "model" fails-often-on long inputs."', text)).toBe(true)
    expect(holdsQuote('“we find that the', text)).toBe(true)
  })

  it('needs short fragments on word boundaries', () => {
    expect(holdsQuote('ten', 'it was often so')).toBe(false)
    expect(holdsQuote('often', 'it was often so')).toBe(true)
    expect(holdsQuote('"—"', 'a — b')).toBe(false)
  })

  it('checks each fragment of an elided quote', () => {
    expect(holdsQuote('We find … long inputs', text)).toBe(true)
    expect(holdsQuote('We find … short inputs', text)).toBe(false)
  })

  it('reads into a neighbouring span', () => {
    expect(holdsQuote('inputs. A second', text)).toBe(false)
    expect(holdsQuote('inputs. A second', text, null, 'A second sentence.')).toBe(true)
  })

  it('leaves a long near miss to the server', () => {
    expect(holdsQuote('the model fails often on short inputs', text)).toBeNull()
  })
})

describe('outgoingCitations', () => {
  const spans = [span(1, 'the cat sat'), span(2, 'on the mat'), span(3, 'and the cat sat on the mat')]

  it('cites anchored spans by the quote, or by their opening words', () => {
    const out = outgoingCitations(note({ span_ids: ['src:1', 'src:2'], quote: 'sat on', quote_status: 'verified' }), spans)
    expect(out.citations).toEqual([
      { spanId: 'src:1', quote: 'sat on', by: 'quote' },
      { spanId: 'src:2', quote: 'sat on', by: 'quote' },
    ])
    expect(out.sure).toBe(true)
  })

  it('sends no unverified quote', () => {
    const out = outgoingCitations(note({ span_ids: ['src:2'], quote: 'a mat', quote_status: 'unverified' }), spans)
    expect(out.citations).toEqual([{ spanId: 'src:2', quote: 'on the mat', by: 'opening' }])
  })

  it('anchors a whole-source quote where it stands alone first', () => {
    const out = outgoingCitations(note({ quote: 'sat on', quote_status: 'verified' }), spans)
    expect(out.citations.map((c) => c.spanId)).toEqual(['src:3'])
    expect(outgoingCitations(note({ quote: 'mat and', quote_status: 'verified' }), spans).citations.map((c) => c.spanId)).toEqual(['src:2'])
    expect(outgoingCitations(note({}), spans).citations).toEqual([])
  })

  it('is unsure when only a long near miss stands in the way', () => {
    const out = outgoingCitations(note({ span_ids: ['src:3'], quote: 'and the dog sat on the mat', quote_status: 'verified' }), spans)
    expect(out).toEqual({ citations: [{ spanId: 'src:3', quote: 'and the cat sat on the mat', by: 'opening' }], sure: false })
  })
})

describe('chairOf and shownQuote', () => {
  it('finds the human chair or moderator', () => {
    expect(chairOf([who('Chair', 'model'), who('reader', 'human')])).toBeNull()
    expect(chairOf([who('reader', 'human'), who('CHAIR', 'human')])?.role).toBe('CHAIR')
    expect(chairOf([who('host', 'human', ['moderate'])])?.role).toBe('host')
  })

  it('shows a quote on one line, cut at 120', () => {
    expect(shownQuote('a\n b')).toBe('a b')
    const long = shownQuote('x'.repeat(130))
    expect(long).toHaveLength(120)
    expect(long.endsWith('…')).toBe(true)
  })
})
