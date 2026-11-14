import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, type App } from 'vue'
import type { Job } from './api'
import ReviewRow from './ReviewRow.vue'
import { toWorksheet } from './worksheet/api'

let app: App | null = null
let host: HTMLElement | null = null

function unmount() {
  app?.unmount()
  host?.remove()
  app = null
}

afterEach(unmount)

const job = { jobId: 'j', title: 'Tanager', role: 'reviewer', createdAt: null, status: 'completed', runStatus: 'completed', decisions: [], report: { key: 'r' }, reports: [] } as unknown as Job

function state(sheet: unknown): string {
  unmount()
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(ReviewRow, { job, group: 'done', program: 'SC', scale: () => undefined, sheet: sheet as never }) })
  app.component('RouterLink', { render() { return h('a') } })
  app.mount(host)
  return host.querySelector('.state')?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
}

describe('ReviewRow', () => {
  it('says under a finished panel where your review stands, as Papers does', () => {
    const fields = [{ id: 'a', required: true, confirmed: true }, { id: 'b', required: true, confirmed: false }]
    expect(state(null)).not.toMatch(/Signed|yours/)
    expect(state(toWorksheet({ fields, missing: ['b'] }))).toMatch(/1 of 2 yours$/)
    const signed = state(toWorksheet({ fields, missing: [], approval: { at: new Date().toISOString(), current: true, counts: {} } }))
    expect(signed).toMatch(/Signed today \d\d:\d\d$/)
    expect(signed).not.toMatch(/yours/)
    expect(state(toWorksheet({ fields, missing: [], approval: { at: '2026-01-01T00:00:00Z', current: false, counts: {} } }))).toMatch(/Changed since you signed$/)
  })
})
