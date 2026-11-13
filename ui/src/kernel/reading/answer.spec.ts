import { describe, expect, it } from 'vitest'
import { localityOf } from './answer'

const role = (route: string, locality: string, node = route.split('/')[0] ?? '') => ({ role: 'reader', modelKey: route.split('/')[1] ?? '', route, locality, node })

describe('localityOf', () => {
  it('tells this machine, the local network and the cloud apart', () => {
    const roles = [role('local/a', 'lan', 'localhost'), role('edge/b', 'lan'), role('claude/c', 'cloud')]
    expect(localityOf('local/a', roles)).toBe('local')
    expect(localityOf('b', roles)).toBe('network')
    expect(localityOf('claude/c', roles)).toBe('cloud')
  })

  it('says nothing when the lineup does not know the model', () => {
    expect(localityOf('x/y', [role('edge/b', 'lan')])).toBeNull()
    expect(localityOf(null, [role('edge/b', 'lan')])).toBeNull()
  })
})
