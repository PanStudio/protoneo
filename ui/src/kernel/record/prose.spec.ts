import { describe, expect, it } from 'vitest'
import { inline, inlineProse, parseProse } from './prose'

describe('parseProse', () => {
  it('turns event ids and ranges into references', () => {
    expect(inline('medians of 3 (e75–e78), see e6, e37.')).toEqual([
      { t: 'text', text: 'medians of 3 ' },
      { t: 'ref', ids: ['e75', 'e76', 'e77', 'e78'], label: 'e75–e78' },
      { t: 'text', text: ', see ' },
      { t: 'ref', ids: ['e6'], label: 'e6' },
      { t: 'text', text: ', ' },
      { t: 'ref', ids: ['e37'], label: 'e37' },
      { t: 'text', text: '.' },
    ])
  })

  it('reads span labels as span references', () => {
    expect(inline('(abstract, s:003) and s:127-s:128.')).toEqual([
      { t: 'text', text: '(abstract, ' },
      { t: 'span', seq: 3, label: 's:003' },
      { t: 'text', text: ') and ' },
      { t: 'span', seq: 127, label: 's:127-s:128' },
      { t: 'text', text: '.' },
    ])
  })

  it('drops brackets that hold only references, and keeps any with words in them', () => {
    expect(inline('Data Elevator [e16, e33] and (s:12; s:14), not (see e9).')).toEqual([
      { t: 'text', text: 'Data Elevator ' },
      { t: 'ref', ids: ['e16'], label: 'e16' },
      { t: 'text', text: ', ' },
      { t: 'ref', ids: ['e33'], label: 'e33' },
      { t: 'text', text: ' and ' },
      { t: 'span', seq: 12, label: 's:12' },
      { t: 'text', text: '; ' },
      { t: 'span', seq: 14, label: 's:14' },
      { t: 'text', text: ', not (see ' },
      { t: 'ref', ids: ['e9'], label: 'e9' },
      { t: 'text', text: ').' },
    ])
  })

  it('leaves words that merely start with e alone', () => {
    expect(inline('the e-mail and e2e tests')).toEqual([{ t: 'text', text: 'the e-mail and e2e tests' }])
  })

  it('reads paragraphs, lists and headings, and never emits markup', () => {
    const blocks = parseProse('## Plan\n\nFirst **fix** the claim.\nStill first.\n\n1. Report 2.40x (e41)\n2. Scope scaling\n\n- <script>x</script>')
    expect(blocks.map((b) => b.type)).toEqual(['h', 'p', 'ol', 'ul'])
    expect(blocks[1]).toEqual({
      type: 'p',
      inline: [
        { t: 'text', text: 'First ' },
        { t: 'b', text: 'fix' },
        { t: 'text', text: ' the claim. Still first.' },
      ],
    })
    const ol = blocks[2]
    expect(ol?.type === 'ol' && ol.start).toBe(1)
    expect(ol?.type === 'ol' && ol.items.length).toBe(2)
    const ul = blocks[3]
    expect(ul?.type === 'ul' && ul.items[0]).toEqual([{ t: 'text', text: '<script>x</script>' }])
  })

  it('keeps numbered items together across blank lines and preserves their starting number', () => {
    expect(parseProse('4. First\n\n5) Second\n\n\n6. Third\n\nAfter')).toEqual([
      {
        type: 'ol',
        start: 4,
        items: [
          [{ t: 'text', text: 'First' }],
          [{ t: 'text', text: 'Second' }],
          [{ t: 'text', text: 'Third' }],
        ],
      },
      { type: 'p', inline: [{ t: 'text', text: 'After' }] },
    ])
  })

  it('keeps bullet items together across blank lines without joining a different list', () => {
    expect(parseProse('- First\n\n* Second\n\n\n• Third\n\n7. Numbered')).toEqual([
      {
        type: 'ul',
        items: [
          [{ t: 'text', text: 'First' }],
          [{ t: 'text', text: 'Second' }],
          [{ t: 'text', text: 'Third' }],
        ],
      },
      { type: 'ol', start: 7, items: [[{ t: 'text', text: 'Numbered' }]] },
    ])
  })

  it('keeps a note\'s line breaks and its words, references and brackets as written', () => {
    expect(parseProse('see [e5]\nand s:12', { breaks: true, refs: false })).toEqual([{ type: 'p', inline: [{ t: 'text', text: 'see [e5]\nand s:12' }] }])
  })

  it('runs a panelist\'s reason into one line whose bracketed event ids are references', () => {
    expect(inlineProse('The cases (e27, e36) rely on it.\n\n- One')).toEqual([
      { t: 'text', text: 'The cases ' },
      { t: 'ref', ids: ['e27'], label: 'e27' },
      { t: 'text', text: ', ' },
      { t: 'ref', ids: ['e36'], label: 'e36' },
      { t: 'text', text: ' rely on it.' },
      { t: 'text', text: ' ' },
      { t: 'text', text: 'One' },
    ])
  })
})
