import { afterEach, describe, expect, it } from 'vitest'
import { readChecks, saveChecks, toChecks } from './checks'

const AT = '2025-05-01T10:42:00.000Z'

describe('live checks', () => {
  afterEach(() => window.localStorage.clear())

  it('keys endpoint probes by id and providers by name, with the time of the probe', () => {
    const checks = toChecks(
      {
        results: {
          localhost: [{ id: 'lmstudio', online: true, models: [{}, {}, {}], loaded_model: 'qwen3' }],
          lan: [{ name: 'homelab', online: false, models: [] }],
          openrouter: { provider: 'openrouter', online: false, models: [], error: 'API unreachable' },
        },
        catalog: [],
      },
      AT,
    )
    expect(checks.lmstudio).toEqual({ id: 'lmstudio', online: true, models: 3, loaded: 'qwen3', error: null, at: AT })
    expect(checks.homelab?.online).toBe(false)
    expect(checks.openrouter).toMatchObject({ online: false, error: 'API unreachable', at: AT })
  })

  it('ignores a body without results and survives a reload', () => {
    expect(toChecks({ detail: 'nope' }, AT)).toEqual({})
    const checks = toChecks({ results: { lan: [{ id: 'gpu', online: true, models: [{}] }] } }, AT)
    saveChecks(checks)
    expect(readChecks()).toEqual(checks)
    window.localStorage.setItem('protoneo.system.checks', '{"gpu":{"online":"yes"}}')
    expect(readChecks()).toEqual({})
  })
})
