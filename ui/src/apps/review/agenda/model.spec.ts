import { describe, expect, it } from 'vitest'
import { agendaHeadline, debateRoundsLeft, protocolPhases, type AgendaItem } from './model'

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

describe('agendaHeadline', () => {
  const item = (kind: AgendaItem['kind'], title: string, detail: string) => ({ item_id: 'x', kind, title, detail }) as AgendaItem
  const claim = 'The headline results (e.g., 31.4× at 16 collectives) are single-point values. So the property cannot be verified.'
  const first = 'The headline results (e.g., 31.4× at 16 collectives) are single-point values.'

  it('trades a clipped title for the first whole sentence, the rest after it, without the kind', () => {
    const head = agendaHeadline(item('reject_case', 'Case for rejection: The headline results (e.g., 31.4× at 16…', claim))
    expect(head).toEqual({ title: first, more: 'So the property cannot be verified.', why: null })
  })

  it("takes a flagged claim from the record and keeps the API's reason apart", () => {
    const why = "This claim's quote does not match the paper."
    const failed = item('unverified', 'Quote failed the check: The headline results (e.g., 31.4× at…', why)
    expect(agendaHeadline(failed, claim)).toEqual({ title: first, more: 'So the property cannot be verified.', why })
    expect(agendaHeadline(failed, null)).toEqual({ title: 'The headline results (e.g., 31.4× at…', more: null, why })
  })

  it('breaks a sentence too long for a heading at its colon', () => {
    const long = `The comparison ${'is measured on a single node where all ranks share one DPA and host memory, '.repeat(2)}so it is unfair: OpenMPI contends for CPU cycles.`
    const head = agendaHeadline(item('reject_case', `Case for rejection: ${long.slice(0, 40)}…`, long))
    expect(head.title).toMatch(/so it is unfair:$/)
    expect(head.more).toBe('OpenMPI contends for CPU cycles.')
  })

  it('leaves a whole title alone', () => {
    const split = item('contested', 'Merit: the panel gave 2, 3', 'The seats disagree.')
    expect(agendaHeadline(split)).toEqual({ title: 'Merit: the panel gave 2, 3', more: null, why: 'The seats disagree.' })
  })
})
