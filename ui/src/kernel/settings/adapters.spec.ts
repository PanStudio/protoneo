import { describe, expect, it } from 'vitest'
import {
  lineupChanges,
  groupLineupRoles,
  lineupNodes,
  roleLabel,
  seatDiversityNotice,
  signInsWanted,
  subscriptionFor,
  type LineupRole,
  type Subscription,
} from './adapters'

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

describe('where a model runs', () => {
  const sub = (provider: string, routePrefix: string | null, legacy = false): Subscription => ({
    provider, name: provider, loggedIn: false, account: null, plan: null, expiresAt: null, legacy,
    enabled: true, experimental: false, hint: null, loginCommand: null, routePrefix,
  })

  it('tells this machine, the local network and the cloud apart, machine first', () => {
    const nodes = lineupNodes({
      name: 'mix',
      roles: [
        { ...role('panel.a', 'claude/sonnet'), locality: 'cloud' },
        role('panel.b', 'edge/qwen'),
        role('panel.c', 'edge/qwen'),
        role('vision', 'localhost/llava'),
      ],
    })
    expect(nodes.map((n) => [n.node, n.where])).toEqual([
      ['localhost', 'machine'],
      ['edge', 'network'],
      ['claude', 'cloud'],
    ])
    expect(nodes[1]?.models[0]?.roles.map((r) => r.role)).toEqual(['panel.b', 'panel.c'])
  })

  it('finds the subscription a cloud route signs in through', () => {
    const subs = [sub('openai', null, true), sub('openai_codex', null), sub('claude_code', 'claude/')]
    expect(subscriptionFor('claude/sonnet', subs)?.provider).toBe('claude_code')
    expect(subscriptionFor('codex/gpt', subs)?.provider).toBe('openai_codex')
    expect(subscriptionFor('edge/qwen', subs)).toBeNull()
  })

  it('counts the seats that wait on a sign-in nobody holds', () => {
    const subs = [sub('openai_codex', null), { ...sub('claude_code', 'claude/'), loggedIn: true }]
    expect(signInsWanted(['codex/gpt', 'edge/qwen', 'codex/gpt', 'claude/sonnet'], subs)).toEqual([
      { provider: 'openai_codex', name: 'openai_codex', seats: 2 },
    ])
  })
})

describe('switching lineups', () => {
  const seat = (role: string, route: string, thinking = false) => ({ role, route, thinking })
  it('lists only the seats whose model, route or thinking changes, panel seats first', () => {
    const mix = [seat('judge', 'claude/sonnet'), seat('panel.skeptic', 'codex/terra', true), seat('reader', 'gpu/qwopus'), seat('dev', 'edge/qwen')]
    const dev = [seat('judge', 'gpu/qwopus', true), seat('panel.skeptic', 'edge/qwen'), seat('reader', 'gpu/qwopus'), seat('dev', 'edge/qwen', true), seat('vision', 'gpu/qwopus')]
    expect(lineupChanges(mix, dev)).toEqual([
      { role: 'panel.skeptic', from: 'codex/terra', to: 'edge/qwen', thinking: false },
      { role: 'judge', from: 'claude/sonnet', to: 'gpu/qwopus', thinking: false },
      { role: 'dev', from: 'edge/qwen', to: 'edge/qwen', thinking: true },
      { role: 'vision', from: null, to: 'gpu/qwopus', thinking: false },
    ])
    expect(lineupChanges(mix, mix)).toEqual([])
  })
})
