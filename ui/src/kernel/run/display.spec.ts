import { describe, expect, it } from 'vitest'
import { runWords } from './display'

describe('runWords', () => {
  it('keeps a raw exception out of the headline', () => {
    expect(runWords('failed', "KeyError: 'decision'", 'error')).toEqual({ label: 'Stopped by an error', detail: "KeyError: 'decision'" })
  })

  it('says a plain cause in the label', () => {
    expect(runWords('failed', 'Analysis timed out on gpu.', null)).toEqual({ label: 'Stopped: Analysis timed out on gpu' })
    expect(runWords('failed', null, 'error')).toEqual({ label: 'Stopped by an error' })
  })

  it('names who holds a waiting, paused or cancelled run and leaves the rest to the kernel label', () => {
    expect(runWords('awaiting_human').label).toBe('Waiting for you')
    expect(runWords('paused').label).toBe('Paused by you')
    expect(runWords('cancelled').label).toBe('Stopped: cancelled by you')
    expect(runWords('completed')).toEqual({})
  })
})
