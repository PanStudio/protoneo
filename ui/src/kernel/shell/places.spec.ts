import { describe, expect, it } from 'vitest'
import { nearestPlace } from './places'

const links = [
  { label: 'Home', to: '/', icon: 'home' },
  { label: 'Papers', to: '/review', icon: 'papers' },
  { label: 'Batches', to: '/review/batches', icon: 'batch' },
  { label: 'Decisions', to: '/decision', icon: 'decide' },
  { label: 'Sources', to: '/sources', icon: 'source' },
]

describe('nearestPlace', () => {
  it('finds a place by its name or its address, give or take a plural', () => {
    expect(nearestPlace('/decisions', links)?.to).toBe('/decision')
    expect(nearestPlace('/batches', links)?.to).toBe('/review/batches')
    expect(nearestPlace('/batch', links)?.to).toBe('/review/batches')
    expect(nearestPlace('/papers', links)?.to).toBe('/review')
    expect(nearestPlace('/source', links)?.to).toBe('/sources')
  })

  it('suggests nothing for an address that names nothing near', () => {
    expect(nearestPlace('/review/foo', links)).toBeNull()
    expect(nearestPlace('/', links)).toBeNull()
  })
})
