import { describe, expect, it } from 'vitest'
import { toHealth } from './adapters'
import { gatewayFix, gatewaySays, gatewayWhere } from './gateway'

const REFUSED =
  "the gateway at http://192.168.1.140:4000/v1 is unreachable: Client error '401 Unauthorized' for url 'http://192.168.1.140:4000/v1/models'"

describe('the model gateway in plain words', () => {
  it('tells a gateway never set up from one that fails, though the server calls both unavailable', () => {
    const unset = toHealth({ status: 'degraded', gateway: { state: 'unavailable', detail: 'no gateway: set LLM_BASE_URL or name a lineup' } })
    const failing = toHealth({ status: 'degraded', gateway: { state: 'unavailable', detail: REFUSED } })
    expect(unset.gateway.state).toBe('unset')
    const fresh = toHealth({ gateway: { state: 'unavailable', detail: 'no lineup file at /data/lineups/lab-mix.yaml' } })
    expect(fresh.gateway.state).toBe('unset')
    expect(gatewayFix(fresh.gateway)).toBeNull()
    expect(failing.gateway).toEqual({ state: 'unreachable', detail: REFUSED })
  })

  it('names where a failing gateway is and what to do about a refused key', () => {
    const g = toHealth({ gateway: { state: 'unavailable', detail: REFUSED } }).gateway
    expect(gatewayWhere(g)).toBe('network')
    expect(gatewaySays(g, null)).toBe("The gateway at 192.168.1.140:4000 refused the server's key, so no seat can reach its model.")
    expect(gatewayFix(g)?.title).toBe('Give the server the gateway key')
    const down = { state: 'unreachable' as const, detail: 'the gateway at http://127.0.0.1:4000/v1 is unreachable: All connection attempts failed' }
    expect(gatewayWhere(down)).toBe('machine')
    expect(gatewayFix(down)?.title).toBe('Start the model gateway')
    expect(gatewayFix({ state: 'unset', detail: null })).toBeNull()
  })
})
