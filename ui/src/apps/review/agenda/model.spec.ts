import { describe, expect, it } from 'vitest'
import { debateRoundsLeft, protocolPhases } from './model'

const respond = (phase: number) => ({ protocolPath: `sequence/${phase}:moderated_debate`, turns: [{ kind: 'respond' }] }) as never
const moderate = (phase: number) => ({ protocolPath: `sequence/${phase}:moderated_debate`, turns: [{ kind: 'moderate' }] }) as never

function phases(debate: Record<string, unknown> | null) {
  return [{ name: 'independent', params: {} }, { name: 'human_gate', params: {} }, ...(debate ? [{ name: 'moderated_debate', params: debate }] : []), { name: 'synthesize', params: {} }]
}

describe('debateRoundsLeft', () => {
  it('allows max_steps plus max_chair_steps before any debate step', () => {
    expect(debateRoundsLeft(phases({ max_steps: 2, max_chair_steps: 1 }), [])).toBe(3)
  })

  it('counts only respond steps of the debate phase against the bound', () => {
    expect(debateRoundsLeft(phases({ max_steps: 2, max_chair_steps: 1 }), [respond(2), moderate(2)])).toBe(2)
  })

  it('never promises rounds past the bound', () => {
    expect(debateRoundsLeft(phases({ max_steps: 1, max_chair_steps: 0 }), [respond(2), respond(2)])).toBe(0)
  })

  it('reports no debate when the run has none', () => {
    expect(debateRoundsLeft(phases(null), [])).toBeNull()
  })

  it('reads a run spec that omits max_chair_steps', () => {
    const body = { spec: { protocol: { params: { phases: [{ name: 'moderated_debate', params: { max_steps: 2 } }] } } } }
    expect(debateRoundsLeft(protocolPhases(body), [])).toBe(5)
  })
})
