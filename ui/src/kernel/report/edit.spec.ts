import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import type { ApiClient } from '../api/client'
import { kernelServicesKey } from '../services'
import { useReportStore } from '../stores/report'
import { toReport } from './adapters'
import { buildEdit, isProtected, isSectionProtected, touchesProtected } from './edit'

const raw = {
  report_id: 'rep1',
  run_id: 'r1',
  template_id: 'tpl',
  revision: 2,
  status: 'edited',
  sections: [
    { section_id: 'summary', title: 'Summary', body_md: 'Machine text.', citations: [{ span_id: 's:1', quote: 'q', status: 'verified' }], status: 'done' },
    { section_id: 'weak', title: 'Weaknesses', body_md: 'Edited by a person.', citations: [], status: 'edited' },
  ],
  structured: { decisions: { overall: { value: 3, label: 'weak yes', method: 'median' } }, metrics: { herding: 0.1 } },
  protected_fields: ['sections.weak', 'decisions.overall.value'],
}

describe('protected fields', () => {
  const report = toReport(raw)

  it('reports which paths and sections a person edited', () => {
    expect(isSectionProtected('weak', report.protectedFields)).toBe(true)
    expect(isSectionProtected('summary', report.protectedFields)).toBe(false)
    expect(isProtected('decisions.overall.value', report.protectedFields)).toBe(true)
    expect(isProtected('decisions.overall.value.x', report.protectedFields)).toBe(true)
    expect(isProtected('decisions.overall', report.protectedFields)).toBe(false)
    expect(touchesProtected('decisions.overall', report.protectedFields)).toBe(true)
    expect(touchesProtected('metrics', report.protectedFields)).toBe(false)
  })

  it('sends only the sections and structured paths that changed', () => {
    expect(buildEdit(report, { summary: 'Machine text.' }, { 'decisions.overall.value': 3 })).toBeNull()
    expect(
      buildEdit(report, { summary: 'Rewritten by me.', weak: 'Edited by a person.' }, { 'decisions.overall.value': 2, 'metrics.herding': 0.1 }),
    ).toEqual({
      section_updates: { summary: 'Rewritten by me.' },
      structured_updates: { 'decisions.overall.value': 2 },
    })
  })

  it('puts the edit and adopts the new revision with its protected fields', async () => {
    const put = vi.fn(async (_path: string, opts: { body: Record<string, unknown> }) => ({
      ...raw,
      revision: 3,
      sections: [{ ...raw.sections[0], body_md: (opts.body.section_updates as Record<string, string>).summary, status: 'edited' }, raw.sections[1]],
      protected_fields: [...raw.protected_fields, 'sections.summary'],
    }))
    const api = { get: vi.fn(async () => raw), put } as unknown as ApiClient
    const app = createApp(defineComponent({ render: () => null }))
    app.provide(kernelServicesKey, { api, apps: [] })
    app.use(createPinia())
    const store = app.runWithContext(() => useReportStore('r1', 'rep1'))
    await store.load()

    const edit = buildEdit(store.report!, { summary: 'Rewritten by me.' }, {})!
    await store.save(edit)

    expect(put).toHaveBeenCalledWith('/api/v1/runs/{id}/reports/{report_id}', {
      path: { id: 'r1', report_id: 'rep1' },
      body: { structured_updates: {}, section_updates: { summary: 'Rewritten by me.' } },
    })
    expect(store.report!.revision).toBe(3)
    expect(isSectionProtected('summary', store.report!.protectedFields)).toBe(true)
  })
})
