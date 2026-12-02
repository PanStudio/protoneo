import { describe, expect, it } from 'vitest'
import type { LineupRole } from './adapters'
import { changedRoles, choiceOptions, draftOf, type ModelChoice } from './lineupEdit'

const role = (r: string, route: string, thinking = false): LineupRole => ({
  role: r, modelKey: r, route, node: route.split('/')[0]!, family: '', contextWindow: null, thinking, locality: 'lan',
})
const choice = (route: string, kind: 'gateway' | 'subscription', node: string, cw: number | null = null): ModelChoice => ({
  route, kind, node, family: '', context_window: cw, thinking: false,
})

describe('lineup seat editor', () => {
  it('lists gateway models by node, then subscriptions, and keeps a held route nobody serves', () => {
    const opts = choiceOptions([choice('claude/sonnet', 'subscription', 'cloud'), choice('edge/q', 'gateway', 'edge'), choice('gpu/g', 'gateway', 'gpu', 131072)], ['laptop/old'])
    expect(opts.map((o) => o.label)).toEqual(['edge · q', 'gpu · g · 128K', 'cloud · sonnet', 'laptop/old (not served now)'])
  })

  it('sends only the roles whose model or thinking changed', () => {
    const roles = [role('panel.technical', 'gpu/q'), role('synthesizer', 'gpu/q', true)]
    const draft = draftOf(roles)
    expect(changedRoles(roles, draft)).toEqual({})
    draft[0]!.route = 'gpu/g'
    draft[1]!.thinking = false
    expect(changedRoles(roles, draft)).toEqual({
      'panel.technical': { route: 'gpu/g', thinking: false },
      synthesizer: { route: 'gpu/q', thinking: false },
    })
  })
})
