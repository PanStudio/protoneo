import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useCommandsStore } from './commands'
import { GO_TO, navChords, useShortcutsStore } from './shortcuts'

describe('shortcuts and command registries', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('triggers mod+k even inside inputs while ignoring single-key and chord shortcuts inside inputs', () => {
    const shortcuts = useShortcutsStore()
    const paletteSpy = vi.fn()
    const helpSpy = vi.fn()
    const homeSpy = vi.fn()

    shortcuts.register({
      id: 'palette',
      keys: 'mod+k',
      display: 'Ctrl+K',
      label: 'Open palette',
      group: 'General',
      allowInInputs: true,
      run: paletteSpy,
    })
    shortcuts.register({
      id: 'help',
      keys: '?',
      display: '?',
      label: 'Help',
      group: 'General',
      run: helpSpy,
    })
    shortcuts.register({
      id: 'home',
      keys: 'g h',
      display: 'g h',
      label: 'Go home',
      group: 'Nav',
      run: homeSpy,
    })

    const input = document.createElement('input')
    document.body.appendChild(input)

    // Inside input: ? and g h do not fire, mod+k does.
    input.dispatchEvent(new KeyboardEvent('keydown', { key: '?', bubbles: true }))
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'g', bubbles: true }))
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'h', bubbles: true }))
    expect(helpSpy).not.toHaveBeenCalled()
    expect(homeSpy).not.toHaveBeenCalled()

    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true, cancelable: true }))
    expect(paletteSpy).toHaveBeenCalledTimes(1)

    // Outside input: ? and g h fire cleanly.
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: '?', shiftKey: true, bubbles: true, cancelable: true }))
    expect(helpSpy).toHaveBeenCalledTimes(1)

    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'g', bubbles: true }))
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'h', bubbles: true }))
    expect(homeSpy).toHaveBeenCalledTimes(1)

    input.remove()
  })

  it('resolves async command providers cleanly', async () => {
    const commands = useCommandsStore()
    const stop = commands.register('test', async () => [
      { id: 'a', label: 'Open settings', group: 'Places', to: '/settings' },
    ])
    await commands.refresh()
    expect(commands.resolved.map((c) => c.id)).toEqual(['a'])
    stop()
    await commands.refresh()
    expect(commands.resolved).toEqual([])
  })

  it('numbers every sidebar link in order, and lists a page\'s own keys before General and Go to', () => {
    const chords = navChords([
      { label: 'Review', to: '/review', links: [{ label: 'Papers', to: '/review' }, { label: 'Programs', to: '/review/programs' }] },
      { label: 'Decide', to: '/decision', links: [] },
    ])
    expect(chords.map((c) => `${c.keys} ${c.label}`)).toEqual(['g h Home', 'g 1 Papers', 'g 2 Programs', 'g 3 Decide', 'g r Runs', 'g s Sources', 'g , Settings'])

    const shortcuts = useShortcutsStore()
    const run = () => undefined
    shortcuts.register({ id: 'b', keys: 'g 1', display: 'g 1', label: 'Papers', group: GO_TO, order: 1, run })
    shortcuts.register({ id: 'a', keys: 'g h', display: 'g h', label: 'Home', group: GO_TO, order: 0, run })
    shortcuts.register({ id: 'help', keys: '?', display: '?', label: 'Help', group: 'General', run })
    shortcuts.register({ id: 'start', keys: 'mod+enter', display: 'Ctrl+Enter', label: 'Start', group: 'Add papers', run })
    expect(shortcuts.groups.map((g) => [g.group, g.items.map((i) => i.id)])).toEqual([
      ['Add papers', ['start']],
      ['General', ['help']],
      [GO_TO, ['a', 'b']],
    ])
  })
})
