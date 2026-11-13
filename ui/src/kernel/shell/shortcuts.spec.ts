import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useCommandsStore } from './commands'
import { useShortcutsStore } from './shortcuts'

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
      display: 'G H',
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
})
