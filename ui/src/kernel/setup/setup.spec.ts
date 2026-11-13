import { describe, expect, it } from 'vitest'
import type { AppRegistry } from '../shell/registry'
import { deriveSetupSteps, discoverAppRoutes, isNothingConfigured, setupNeedsChecklist } from './setup'

const fakeApps: AppRegistry = [
  {
    name: 'alpha',
    navLabel: 'Alpha',
    icon: 'document',
    routes: [
      { path: '/alpha', component: { template: '<div />' } },
      { path: '/alpha/new', component: { template: '<div />' } },
      { path: '/alpha/programs', component: { template: '<div />' } },
      { path: '/alpha/programs/import', component: { template: '<div />' } },
    ],
  },
]

describe('first-run setup state', () => {
  it('detects when nothing is configured versus when a lineup or gateway exists', () => {
    expect(
      isNothingConfigured({
        health: { status: 'degraded', version: '0.3.0', gateway: { state: 'unreachable', detail: 'down' } },
        lineup: null,
        subscriptions: [],
        catalogCount: 0,
      }),
    ).toBe(true)

    expect(
      isNothingConfigured({
        health: { status: 'ok', version: '0.3.0', gateway: { state: 'ok', detail: null } },
        lineup: null,
        subscriptions: [],
        catalogCount: 0,
      }),
    ).toBe(false)
  })

  it('discovers program and document links from the app registry generically', () => {
    expect(discoverAppRoutes(fakeApps)).toEqual({
      programsTo: '/alpha/programs',
      programImportTo: '/alpha/programs/import',
      documentsTo: '/alpha/new',
    })
    expect(discoverAppRoutes([])).toEqual({
      programsTo: null,
      programImportTo: null,
      documentsTo: '/sources',
    })
  })

  it('derives step completion from live readiness, sources and runs', () => {
    const steps = deriveSetupSteps({
      health: { status: 'ok', version: '0.3.0', gateway: { state: 'ok', detail: null } },
      lineup: {
        name: 'lab-dev',
        roles: [
          {
            role: 'panel.technical',
            modelKey: 'qwopus',
            route: 'gpu/qwopus',
            node: 'gpu',
            family: 'qwen',
            contextWindow: 131072,
            thinking: false,
            locality: 'lan',
          },
          {
            role: 'synthesizer',
            modelKey: 'qwopus_reason',
            route: 'gpu/qwopus',
            node: 'gpu',
            family: 'qwen',
            contextWindow: 131072,
            thinking: true,
            locality: 'lan',
          },
        ],
      },
      subscriptions: [],
      catalogCount: 2,
      sourceCount: 3,
      runCount: 1,
      completedSteps: new Set(),
      apps: fakeApps,
    })

    expect(steps.map((s) => [s.id, s.state])).toEqual([
      ['models', 'done'],
      ['seats', 'done'],
      ['program', 'done'],
      ['documents', 'done'],
    ])
    expect(setupNeedsChecklist(steps)).toBe(false)
  })

  it('says which models are cloud, and keeps cloud seats going when the gateway fails', () => {
    const claude = {
      provider: 'claude', name: 'Claude subscription', loggedIn: true, account: null, plan: null, expiresAt: null,
      legacy: false, enabled: true, experimental: false, hint: null, loginCommand: null, routePrefix: 'claude/',
    }
    const seat = (role: string, route: string, locality: string) => ({
      role, modelKey: role, route, node: route.split('/')[0]!, family: 'f', contextWindow: null, thinking: false, locality,
    })
    const base = {
      health: { status: 'degraded', version: '0.3.0', gateway: { state: 'unreachable' as const, detail: 'down' } },
      subscriptions: [claude],
      catalogCount: 0,
      sourceCount: 0,
      runCount: 0,
      completedSteps: new Set<never>(),
      apps: fakeApps,
    }
    const cloudOnly = deriveSetupSteps({ ...base, lineup: { name: 'cloud', roles: [seat('panel.a', 'claude/sonnet', 'cloud')] } })
    expect(cloudOnly[0]!.summary).toBe('Gateway not answering · Cloud: Claude signed in')
    expect(cloudOnly[1]!.state).toBe('done')
    const mixed = deriveSetupSteps({ ...base, lineup: { name: 'mix', roles: [seat('panel.a', 'claude/sonnet', 'cloud'), seat('reader', 'box/q', 'lan')] } })
    expect(mixed[1]!.state).toBe('attention')
    expect(mixed[1]!.summary).toContain('1 seat needs the gateway, and it does not answer.')
  })
})
