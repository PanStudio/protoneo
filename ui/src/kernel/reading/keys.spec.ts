import { describe, expect, it } from 'vitest'
import { roomAction } from './keys'

const key = (k: string, over: Partial<KeyboardEvent> = {}) =>
  ({ key: k, ctrlKey: false, metaKey: false, altKey: false, target: null, defaultPrevented: false, ...over }) as KeyboardEvent

describe('roomAction', () => {
  it('maps plain keys and ignores modified ones', () => {
    expect(roomAction(key('j'))).toBe('next')
    expect(roomAction(key('K', { shiftKey: true }))).toBe('previous-section')
    expect(roomAction(key(']'))).toBe('next-figure')
    expect(roomAction(key('?'))).toBe('help')
    expect(roomAction(key('j', { ctrlKey: true }))).toBeNull()
    expect(roomAction(key('x'))).toBeNull()
  })

  it('leaves letters to a field being typed in but still hears Escape', () => {
    const field = document.createElement('textarea')
    expect(roomAction(key('n', { target: field }))).toBeNull()
    expect(roomAction(key('Escape', { target: field }))).toBe('leave')
  })
})
