import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { TOAST_MS, useToastsStore } from './toasts'

describe('toasts store', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    setActivePinia(createPinia())
  })
  afterEach(() => vi.useRealTimers())

  it('lets notices leave after six seconds but keeps errors until dismissed', () => {
    const toasts = useToastsStore()
    toasts.push('Saved', 'ok')
    const error = toasts.push('Could not save', 'bad')
    vi.advanceTimersByTime(TOAST_MS)
    expect(toasts.items.map((t) => t.id)).toEqual([error])
    toasts.dismiss(error)
    expect(toasts.items).toEqual([])
  })

  it('records the actor and still accepts a duration in milliseconds', () => {
    const toasts = useToastsStore()
    toasts.push('Report ready', 'info', { actor: 'machine' })
    toasts.push('Copied', 'ok', 1000)
    expect(toasts.items.map((t) => t.actor)).toEqual(['machine', 'you'])
    vi.advanceTimersByTime(1000)
    expect(toasts.items).toHaveLength(1)
  })

  it('lets a newer toast with the same key take the older one\'s place', () => {
    const toasts = useToastsStore()
    toasts.push('Saved how documents are read', 'ok')
    toasts.push('Dark theme', 'ok', { key: 'appearance' })
    toasts.push('Light theme', 'ok', { key: 'appearance' })
    expect(toasts.items.map((t) => t.text)).toEqual(['Saved how documents are read', 'Light theme'])
  })
})
