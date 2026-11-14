import { describe, expect, it } from 'vitest'
import { answerFailure } from './answer'
import { localityOf } from './locality'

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

describe('answerFailure', () => {
  const said = (code: string) =>
    `no model gateway for 'edge/q': the gateway at http://192.168.1.4:4000/v1 is unreachable: Client error '${code}' for url 'http://192.168.1.4:4000/v1/models'`

  it('names the gateway and the one thing to do, keeping what the server said', () => {
    const refused = answerFailure(said('401 Unauthorized'))
    expect(refused.says).toBe("The reader could not answer: the gateway at 192.168.1.4:4000 refused the server's key.")
    expect(refused.next).toMatch(/key the gateway expects/)
    expect(refused.detail).toBe(said('401 Unauthorized'))
    expect(answerFailure(said('502 Bad Gateway'), 'The reader cannot answer yet').says).toBe('The reader cannot answer yet: the gateway at 192.168.1.4:4000 does not answer.')
  })

  it('says a short plain reason as it is, and folds a long one away', () => {
    expect(answerFailure('the reader took longer than 120 s')).toEqual({ says: 'The reader could not answer: it took longer than 120 s.', next: null, detail: null })
    expect(answerFailure(`ValueError: ${'x'.repeat(200)}`)).toMatchObject({ says: 'The reader could not answer.', next: null })
    expect(answerFailure(null)).toEqual({ says: 'The reader could not answer.', next: null, detail: null })
  })
})
