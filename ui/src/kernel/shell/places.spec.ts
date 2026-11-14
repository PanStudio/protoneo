import { describe, expect, it } from 'vitest'
import { movedItem, nearestPlace } from './places'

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

describe('movedItem', () => {
  const routes = [/^\/review\/batches\/[^/]+$/, /^\/decision\/runs\/[^/]+$/, /^\/runs\/[^/]+$/]
  const resolves = (to: string) => routes.some((r) => r.test(to))
  const withRuns = [...links, { label: 'Runs', to: '/runs', icon: 'runs' }]

  it('finds the item under the place a leading segment names', () => {
    expect(movedItem('/batches/b1', links, resolves)).toEqual({ label: 'Batches', to: '/review/batches/b1' })
    expect(movedItem('/decisions/runs/r1', withRuns, resolves)).toEqual({ label: 'Decisions', to: '/decision/runs/r1' })
  })

  it('suggests nothing where the app has no page', () => {
    expect(movedItem('/batches/b1/extra', links, resolves)).toBeNull()
    expect(movedItem('/review/foo', links, resolves)).toBeNull()
    expect(movedItem('/batches', links, resolves)).toBeNull()
  })
})
