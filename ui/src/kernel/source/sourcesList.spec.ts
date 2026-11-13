import { describe, expect, it } from 'vitest'
import { countStates, factsOf, readStateOf } from './sourcesList'

const progress = (read: number[], pages: number) => ({ pages, read: new Set(read), share: read.length / pages })

describe('readStateOf', () => {
  it('says where the reader stands with a ready paper', () => {
    expect(readStateOf({ status: 'ready' }, null)).toBe('unread')
    expect(readStateOf({ status: 'ready' }, progress([], 9))).toBe('unread')
    expect(readStateOf({ status: 'ready' }, progress([1, 2], 9))).toBe('reading')
    expect(readStateOf({ status: 'ready' }, progress([1, 2, 3], 3))).toBe('read')
  })

  it('puts parsing and failed papers before any reading', () => {
    expect(readStateOf({ status: 'parsing' }, progress([1], 3))).toBe('parsing')
    expect(readStateOf({ status: 'pending' }, null)).toBe('parsing')
    expect(readStateOf({ status: 'failed' }, null)).toBe('failed')
  })

  it('counts each state', () => {
    expect(countStates(['unread', 'reading', 'unread'])).toEqual({ unread: 2, reading: 1, read: 0, parsing: 0, failed: 0 })
  })
})

describe('factsOf', () => {
  it('names the kind, length and objects, counting one and many', () => {
    const meta = { page_count: 9, char_count: 53020, kinds: { figure: 1, table: 6, paragraph: 58 } }
    expect(factsOf({ kind: 'document', mime: 'application/pdf', meta })).toEqual(['PDF', '9 pages', 'about 8,800 words', '1 figure', '6 tables'])
  })

  it('leaves out what the parser did not count', () => {
    expect(factsOf({ kind: 'text', mime: 'text/plain', meta: { char_count: 7881, page_count: null } })).toEqual(['Text', 'about 1,300 words'])
    expect(factsOf({ kind: 'latex', mime: 'application/zip', meta: {} })).toEqual(['LaTeX'])
  })
})
