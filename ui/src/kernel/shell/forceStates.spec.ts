import { describe, expect, it } from 'vitest'
import { forceSelector } from './forceStates'

describe('forceSelector', () => {
  it('keys each held state on a class, inside :not and :has too', () => {
    expect(forceSelector('.pn-input:hover:not(:disabled):not(:focus)')).toBe(
      '.pn-input.pn-force-hover:not(:disabled):not(.pn-force-focus)',
    )
    expect(forceSelector('.pn-open-row:has(.pn-cover:focus-visible)::before')).toBe(
      '.pn-open-row:has(.pn-cover.pn-force-focus-visible)::before',
    )
    expect(forceSelector('.pn-btn[data-v-1]:active, .row:focus-within .pn-chev')).toBe(
      '.pn-btn[data-v-1].pn-force-active, .row.pn-force-focus-within .pn-chev',
    )
  })

  it('leaves a rule with no held state alone', () => {
    expect(forceSelector('.pn-btn:disabled')).toBeNull()
    expect(forceSelector('a:hovered, .x:focus-ring')).toBeNull()
  })
})
