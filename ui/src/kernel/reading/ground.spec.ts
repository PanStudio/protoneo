import { describe, expect, it } from 'vitest'
import { effectScope, nextTick, reactive } from 'vue'
import type { Span } from '../source/adapters'
import { useGround } from './ground'

const span = (id: string, text: string, page = 3): Span =>
  ({ spanId: id, seq: 1, kind: 'paragraph', text, locator: { page, bbox: null, sectionPath: [] } }) as unknown as Span

function setup(found: (spanId: string, quote: string) => Promise<boolean>, status = 'ready') {
  const store = reactive({ status, spans: [span('s:1', 'The model reaches 91% accuracy on the held-out set.')] })
  const scope = effectScope()
  const g = scope.run(() => useGround(() => store, () => ({ ground: found })))!
  return { store, g }
}

describe('useGround', () => {
  it('says plainly when the words are on neither the page nor the cited span', async () => {
    const { g } = setup(async () => false)
    await g.ground('s:1', 'accuracy fell to 40 percent')
    expect(g.unplaced.value).toEqual({ quote: 'accuracy fell to 40 percent', page: 3, known: true })
  })

  it('stays quiet when the span holds the words, painted or not', async () => {
    const { g } = setup(async () => false)
    await g.ground('s:1', 'reaches 91% accuracy')
    expect(g.unplaced.value).toBeNull()
    const painted = setup(async () => true)
    await painted.g.ground('s:1', 'anything at all')
    expect(painted.g.unplaced.value).toBeNull()
  })

  it('names a cited span the source does not have', async () => {
    const { g } = setup(async () => false)
    await g.ground('s:9', 'reaches 91% accuracy')
    expect(g.unplaced.value).toMatchObject({ page: null, known: false })
  })

  it('waits for the source, and drops an answer a newer request overtook', async () => {
    const { store, g } = setup(async (_id, quote) => (await nextTick(), quote === 'second'), 'loading')
    const first = g.ground('s:1', 'not here at all')
    const second = g.ground('s:1', 'second')
    store.status = 'ready'
    await Promise.all([first, second])
    expect(g.unplaced.value).toBeNull()
  })

  it('hands the passage back once a loading source has its spans', async () => {
    const { store, g } = setup(async () => true, 'loading')
    const taken: string[] = []
    const asked = g.ground('s:1', 'reaches 91%', () => taken.push('first'))
    store.status = 'ready'
    await asked
    await g.ground('s:1', 'reaches 91%', () => taken.push('again'))
    expect(taken).toEqual(['first'])
  })

  it('holds a quote in hand only when the stored span has its words', () => {
    const { g } = setup(async () => true)
    expect(g.held('s:1', 'reaches 91% accuracy')).toBe('reaches 91% accuracy')
    expect(g.held('s:1', 'accuracy fell')).toBeNull()
    expect(g.held('s:1', null)).toBeNull()
  })
})
