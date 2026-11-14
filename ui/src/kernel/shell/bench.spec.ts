import { describe, expect, it } from 'vitest'
import { stillStopped } from './bench'

const run = (id: string, status: string, title: string, at: string, app = 'review') => ({ id, app, title, status, createdAt: at })

describe('stillStopped', () => {
  it('drops a stop once the same paper was started again', () => {
    // ZeRO stopped twice on quorum, then the third run reached the agenda.
    const items = [
      run('r3', 'awaiting_human', 'ZeRO', '2026-11-14T06:31:00Z'),
      run('r2', 'failed', 'ZeRO', '2026-11-14T06:25:00Z'),
      run('r1', 'failed', 'ZeRO', '2026-11-14T06:16:00Z'),
      run('h1', 'failed', 'Kestrel', '2026-11-13T09:00:00Z'),
    ]
    expect(stillStopped(items).map((r) => r.id)).toEqual(['h1'])
  })

  it('keeps only the latest of repeated stops, and keeps other apps and untitled runs apart', () => {
    const items = [
      run('r2', 'interrupted', 'ZeRO', '2026-11-14T06:25:00Z'),
      run('r1', 'failed', 'ZeRO', '2026-11-14T06:16:00Z'),
      run('w1', 'completed', 'ZeRO', '2026-11-14T07:00:00Z', 'write'),
      run('u2', 'completed', '', '2026-11-14T07:00:00Z'),
      run('u1', 'failed', '', '2026-11-14T06:00:00Z'),
    ]
    expect(stillStopped(items).map((r) => r.id)).toEqual(['r2', 'u1'])
  })
})
