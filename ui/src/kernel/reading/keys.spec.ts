import { afterEach, describe, expect, it } from 'vitest'
import { createApp, defineComponent } from 'vue'
import { KEY_GROUPS, leaveField, roomAction, useRoomKeys, type RoomAction } from './keys'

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

  it('zooms with + or =, out with -, and fits with 0', () => {
    expect(['+', '=', '-', '0'].map((k) => roomAction(key(k)))).toEqual(['zoom-in', 'zoom-in', 'zoom-out', 'fit'])
  })

  it('lists every action on the key sheet once, each with a key that reaches it', () => {
    const listed = KEY_GROUPS.flatMap((g) => g.rows.flatMap((r) => r.keys))
    expect(new Set(listed.map((k) => k.action)).size).toBe(listed.length)
    expect(listed.every((k) => roomAction(key(k.key === 'Esc' ? 'Escape' : k.key)) === k.action)).toBe(true)
  })

  it('leaves letters to a field being typed in but still hears Escape', () => {
    const field = document.createElement('textarea')
    expect(roomAction(key('n', { target: field }))).toBeNull()
    expect(roomAction(key('Escape', { target: field }))).toBe('leave')
  })
})

describe('useRoomKeys', () => {
  afterEach(() => document.body.replaceChildren())

  it('stays quiet, Escape included, while a modal dialog is open', () => {
    const heard: RoomAction[] = []
    const app = createApp(defineComponent({ setup: () => useRoomKeys(() => true, (a) => void heard.push(a)), render: () => null }))
    app.mount(document.body.appendChild(document.createElement('div')))
    const press = (k: string) => window.dispatchEvent(new KeyboardEvent('keydown', { key: k, cancelable: true }))
    press('j')
    const modal = Object.assign(document.createElement('div'), { role: 'dialog' })
    modal.setAttribute('aria-modal', 'true')
    document.body.append(modal)
    press('j')
    press('Escape')
    modal.remove()
    press('Escape')
    expect(heard).toEqual(['next', 'leave'])
    app.unmount()
  })
})

describe('leaveField', () => {
  afterEach(() => document.body.replaceChildren())

  it("leaves the room's own text box and nothing outside the room", () => {
    const room = document.body.appendChild(document.createElement('div'))
    const ask = room.appendChild(document.createElement('textarea'))
    const outside = document.body.appendChild(document.createElement('input'))
    outside.focus()
    expect(leaveField(room)).toBe(false)
    expect(document.activeElement).toBe(outside)
    ask.focus()
    expect(leaveField(room)).toBe(true)
    expect(document.activeElement).toBe(document.body)
    expect(leaveField(room)).toBe(false)
  })
})
