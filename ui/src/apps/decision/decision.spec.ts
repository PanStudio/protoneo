import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick } from 'vue'
import type { ApiClient } from '../../kernel/api/client'
import { ApiError } from '../../kernel/api/problem'
import type { RunInfo } from '../../kernel/run/adapters'
import { kernelServicesKey } from '../../kernel/services'
import AdrReport from './AdrReport.vue'
import { checkOptions, draftFromRun } from './api'
import { decisionsWaiting } from './lanes'
import { useDecisionStore } from './store'

describe('checkOptions', () => {
  it('blocks a launch the server would refuse', () => {
    const one = checkOptions([{ optionId: 'A', label: 'Postgres' }, { optionId: '', label: '' }])
    expect(one.overall).toBe('A decision needs at least two options.')
    expect(one.rows[1]).toMatch(/short ID/)

    const dup = checkOptions([{ optionId: 'a', label: '' }, { optionId: 'A', label: '' }, { optionId: 'B c', label: '' }])
    expect(dup.rows).toEqual([null, 'Same ID as option 1.', 'Use letters, digits, _ or - only, at most 40.'])
    expect(dup.overall).toBeNull()

    expect(checkOptions([{ optionId: 'A', label: '' }, { optionId: 'B', label: 'Managed log' }])).toEqual({ rows: [null, null], overall: null })
  })
})

describe('draftFromRun', () => {
  it('reads back the record, program and options a decision was started with', () => {
    const run = {
      spec: {
        title: 'ADR-012',
        sources: ['src_1'],
        meta: { program_id: 'adr', options: [{ option_id: 'A', label: 'SQLite' }, { option_id: 'B', label: 'JSON files' }] },
      },
    }
    expect(draftFromRun(run)).toEqual({
      sourceId: 'src_1',
      programId: 'adr',
      title: 'ADR-012',
      options: [{ optionId: 'A', label: 'SQLite' }, { optionId: 'B', label: 'JSON files' }],
    })
  })
})

describe('decisionsWaiting', () => {
  it('lists answers first, then completed panels with no choice yet', () => {
    const run = (runId: string, status: RunInfo['status'], createdAt: string): RunInfo => ({
      runId, app: 'decision', title: `ADR ${runId}`, status, stopReason: null, error: null, createdAt, startedAt: null, finishedAt: null,
      criteria: [], participants: [], usage: {}, summary: {}, lineup: null, meta: {}, protocolPhases: [],
    })
    const chosen = new Set(['done'])
    const waiting = decisionsWaiting(
      [run('choose', 'completed', '2025-01-01'), run('done', 'completed', '2025-01-01'), run('busy', 'running', '2025-01-01'), run('answer', 'awaiting_human', '2025-01-02')],
      (id) => (chosen.has(id) ? { option: 'A', at: '' } : null),
    )
    expect(waiting.map((w) => [w.id, w.action, w.say])).toEqual([
      ['answer', 'Answer the panel', 'The panel waits on your answer'],
      ['choose', 'Choose the option', 'The panel has proposed; the choice is yours'],
    ])
    expect(waiting[0]).toMatchObject({ title: 'ADR answer', to: '/decision/runs/answer' })
  })
})

describe('AdrReport', () => {
  afterEach(() => document.body.replaceChildren())

  it('redraws the radios at the saved choice when one does not save, so picking it again sends again', async () => {
    const put = vi.fn(async () => {
      throw new ApiError({ type: 'about:blank', title: 'Conflict', status: 409, detail: 'the run moved on' })
    })
    const api = { get: vi.fn(async () => []), put } as unknown as ApiClient
    const record = { report: { structured: {}, sections: [], createdAt: '' }, checked: true, busy: false, store: null, failure: null, build: () => undefined }
    const app = createApp({
      render: () => h(AdrReport, { runId: 'r1', record, finished: true, stopped: null, proposed: 'A', labels: { A: 'Postgres', B: 'SQLite' }, roster: { resolve: () => null }, event: () => null } as never),
    })
    app.provide(kernelServicesKey, { api, apps: [] })
    app.use(createPinia())
    app.mount(document.body.appendChild(document.createElement('div')))
    const radio = (v: string) => document.querySelector<HTMLInputElement>(`input[type="radio"][value="${v}"]`)!
    const settle = async () => {
      for (let i = 0; i < 3; i++) await new Promise((r) => setTimeout(r))
      await nextTick()
    }

    radio('B').click()
    await settle()
    expect(radio('B').checked).toBe(false)
    expect(document.activeElement).toBe(radio('B'))
    expect(document.querySelector('[role="alert"]')?.textContent).toMatch(/not saved: Conflict: the run moved on/)

    radio('B').click()
    await settle()
    expect(put).toHaveBeenCalledTimes(2)
  })
})

describe('useDecisionStore', () => {
  it('reads the runs and your choices in one request that callers at once share', async () => {
    const get = vi.fn(async (path: string) => {
      if (path !== '/api/v1/apps/decision/overview') throw new Error(`unexpected read ${path}`)
      return {
        runs: [{ run_id: 'r1', app: 'decision', title: 'ADR r1', status: 'completed', created_at: '2026-01-01T00:00:00Z' }],
        choices: [{ run_id: 'r1', option_id: 'B', chosen_at: '2026-01-02T00:00:00Z' }],
      }
    })
    const app = createApp({ render: () => null })
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const store = app.runWithContext(() => useDecisionStore())

    await Promise.all([store.refresh(), store.refresh()])

    expect(get).toHaveBeenCalledTimes(1)
    expect(store.runs.map((r) => r.title)).toEqual(['ADR r1'])
    expect(store.choiceOf('r1')?.option).toBe('B')
    expect(store.runsStatus).toBe('ready')
  })
})
