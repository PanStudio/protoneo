import { describe, expect, it } from 'vitest'
import { groupLineupRoles, roleLabel, seatDiversityNotice, type LineupRole } from './adapters'

function role(name: string, route: string, thinking = false): LineupRole {
  return {
    role: name,
    modelKey: name,
    route,
    node: route.split('/')[0] ?? 'local',
    family: 'qwen',
    contextWindow: 131072,
    thinking,
    locality: 'lan',
  }
}

describe('lineup role grouping and diversity', () => {
  it('groups lineup roles into Panel seats, Writers and Reading', () => {
    const groups = groupLineupRoles([
      role('dev', 'edge/qwen3.8'),
      role('panel.technical', 'gpu/qwopus'),
      role('panel.skeptic', 'edge/qwen3.8'),
      role('synthesizer', 'gpu/qwopus', true),
      role('report_writer', 'gpu/qwopus', true),
      role('vision', 'gpu/qwopus'),
      role('analysis', 'gpu/qwopus'),
    ])
    expect(groups.map((g) => [g.id, g.label, g.roles.map((r) => r.role)])).toEqual([
      ['seats', 'Panel seats', ['panel.technical', 'panel.skeptic']],
      ['writers', 'Writers', ['synthesizer', 'report_writer']],
      ['reading', 'Reading', ['dev', 'vision', 'analysis']],
    ])
    expect(roleLabel('panel.technical')).toBe('Technical')
    expect(roleLabel('report_writer')).toBe('Report writer')
  })

  it('reports when panel seats share models and stays quiet when all differ', () => {
    expect(
      seatDiversityNotice([role('panel.technical', 'gpu/qwopus'), role('panel.skeptic', 'edge/qwen3.8')]),
    ).toBeNull()

    expect(
      seatDiversityNotice([role('panel.technical', 'gpu/qwopus'), role('panel.clarity', 'gpu/qwopus')]),
    ).toBe('All 2 panel seats share qwopus. Seat diversity comes from scoped mandates rather than separate models.')

    expect(
      seatDiversityNotice([
        role('panel.technical', 'gpu/qwopus'),
        role('panel.clarity', 'gpu/qwopus'),
        role('panel.skeptic', 'edge/qwen3.8'),
      ]),
    ).toBe('2 seats share qwopus (2 distinct models across 3 panel seats).')
  })
})
