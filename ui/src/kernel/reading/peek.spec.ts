import { describe, expect, it } from 'vitest'
import { aidsIn, markerAt, markerNumbers, misnamed, namedBefore, referenceLine, referenceLines, rejoinAccents, termAt, termsOf } from './peek'
import type { DefinitionAid } from './types'

const aid = (term: string, meaning: string, start = 0): DefinitionAid =>
  ({ term, meaning, kind: 'abbreviation', interpretation: 'extractive', citation: { span_id: `s:${start}`, quote: `${meaning} (${term})`, start, end: start + 1, status: 'verified', origin: 'source', page: 1 } }) as DefinitionAid

describe('citation markers', () => {
  it('reads lists and ranges, and leaves an absurd range as its ends', () => {
    expect(markerNumbers('3, 5–7')).toEqual([3, 5, 6, 7])
    expect(markerNumbers('12; 4-4')).toEqual([12, 4])
    expect(markerNumbers('1-9999')).toEqual([1])
  })

  it('finds the marker under an offset and nothing beside it', () => {
    const text = 'as in prior work [2, 9–11]. We'
    expect(markerAt(text, 18)).toEqual({ start: 17, end: 26, numbers: [2, 9, 10, 11] })
    expect(markerAt(text, 26)).toBeNull()
    expect(markerAt('in [a] and [x1]', 4)).toBeNull()
  })
})

describe('defined terms', () => {
  const terms = termsOf([aid('DPA', 'Data Path Accelerator'), aid('DPA', 'Data Path Accelerator', 9), aid('MR', 'memory registrations'), aid('Gaussian process', 'GP')])

  it('keeps one entry per term, the first the paper gives', () => {
    expect(terms.map((t) => [t.term, t.citation.start])).toEqual([['DPA', 0], ['MR', 0], ['Gaussian process', 0]])
  })

  it('matches an acronym as written and in the plural, never inside a longer word', () => {
    expect(termAt('two DPAs run', 5, terms)).toMatchObject({ start: 4, end: 8, aid: { term: 'DPA' } })
    expect(termAt('an MRI scan', 4, terms)).toBeNull()
    expect(termAt('dpa', 1, terms)).toBeNull()
  })

  it('matches a word term in any case', () => {
    expect(termAt('A gaussian Process fits', 5, terms)).toMatchObject({ start: 2, end: 18 })
  })
  it('lists every marker and term in a line, in order', () => {
    const found = aidsIn('Each DPA [3, 5] holds two MRs [7].', terms)
    expect(found.map((f) => ('numbers' in f ? f.numbers : f.aid.term))).toEqual(['DPA', [3, 5], 'MR', [7]])
  })
})

describe('a reference in one line', () => {
  it('reads author-first entries with initials and "et al."', () => {
    expect(referenceLine({ text: 'Jimmy Lei Ba, Jamie Ryan Kiros, and Geoffrey E Hinton. Layer normalization. arXiv preprint arXiv:1607.06450 , 2016.', year: 2016 }))
      .toEqual({ who: 'Ba et al.', title: 'Layer normalization', year: 2016 })
    expect(referenceLine({ text: 'Sepp Hochreiter and Jürgen Schmidhuber. Long short-term memory. Neural computation, 9(8):1735–1780, 1997.', year: null }))
      .toEqual({ who: 'Hochreiter and Schmidhuber', title: 'Long short-term memory', year: 1997 })
  })

  it('reads quoted IEEE titles, keeping an apostrophe or a question mark inside them', () => {
    expect(referenceLine({ text: "F. Schimmelpfennig, J. Sass, and A. Brinkmann, 'Employ smartnics' data path accelerators for ordered key-value stores,' 2026.", year: 2026 }))
      .toEqual({ who: 'Schimmelpfennig et al.', title: "Employ smartnics' data path accelerators for ordered key-value stores", year: 2026 })
    expect(referenceLine({ text: "T. Hoefler and A. Lumsdaine, 'Message progression - to thread or not to thread?' in Proc. Cluster , 2008.", year: 2008 }).title)
      .toBe('Message progression - to thread or not to thread?')
  })

  it('names a body whole and rejoins accents a PDF set apart', () => {
    expect(referenceLine({ text: "U.S. Department of Energy, 'American Science Cloud,' 2025.", year: 2025 }).who).toBe('U.S. Department of Energy')
    expect(referenceLine({ text: "E. Ayg¨ un, A. Belyaeva, G. Comanici et al. , 'An AI system,' Nature , 2026.", year: 2026 }).who).toBe('Aygün et al.')
    expect(rejoinAccents('Garc´ ıa and Tram` er')).toBe('García and Tramèr')
  })

  it('reads "——" for the authors as the entry before', () => {
    const refs = [
      { text: "NVIDIA, 'Dpa development,' 2026.", year: 2026 },
      { text: "--, 'Dpa subsystem,' 2026.", year: 2026 },
      { text: "———, 'Doca dpa,' 2026.", year: 2026 },
    ]
    expect([...referenceLines(refs).values()]).toEqual([
      { who: 'NVIDIA', title: 'Dpa development', year: 2026 },
      { who: 'NVIDIA', title: 'Dpa subsystem', year: 2026 },
      { who: 'NVIDIA', title: 'Doca dpa', year: 2026 },
    ])
  })
})

describe('a marker after a named author', () => {
  const refs = [
    { number: 11, text: "J. Suchal and P. Návrat, 'Full Text Search Engine as Scalable k-Nearest Neighbor Recommendation System,' 2010.", year: 2010 },
    { number: 24, text: 'J. Wang, X. Yi, R. Guo, and H. Jin, “Milvus: A purpose-built vector data management system,” in SIGMOD, 2021.', year: 2021 },
    { number: 40, text: 'M. Wang, X. Xu, Q. Yue, and Y. Wang, “A comprehensive survey and experimental comparison of graph-based ANNS,” VLDB, 2021.', year: 2021 },
    { number: 41, text: 'I. Azizi, K. Echihabi, and T. Palpanas, “Graph-Based Vector Search: An Experimental Evaluation,” 2025.', year: 2025 },
    { number: 47, text: '‘BFQ Budget Fair Queueing Document,’ https://www.kernel.org/doc/html/latest/block/bfq-iosched.html, 2025.', year: 2025 },
    { number: 5, text: 'J. Axboe, “Kyber I/O scheduler,” 2017.', year: 2017 },
  ]
  const lines = referenceLines(refs)
  const at = (n: number) => refs.find((r) => r.number === n) ?? null

  it('reads the author a sentence names before its marker', () => {
    expect(namedBefore('as shown by Azizi et al. ')).toBe('Azizi')
    expect(namedBefore('following Li and Hoefler, ')).toBe('Li')
    expect(namedBefore('the scheduler of ')).toBeNull()
  })

  it('says when the entry is not by the author named, and which entries are', () => {
    expect(misnamed('Azizi', [at(11)], lines)).toEqual({ name: 'Azizi', leads: [at(41)] })
    expect(misnamed('Wang', [at(47)], lines)).toEqual({ name: 'Wang', leads: [at(24), at(40)] })
  })

  it('keeps quiet when the entry carries the name, an entry is missing, or the name leads nothing', () => {
    expect(misnamed('Azizi', [at(41)], lines)).toBeNull()
    expect(misnamed('Wang', [at(40)], lines)).toBeNull()
    expect(misnamed('Navrat', [at(11)], lines)).toBeNull()
    expect(misnamed('Azizi', [null], lines)).toBeNull()
    expect(misnamed('Kyber', [at(47)], lines)).toBeNull()
  })
})
