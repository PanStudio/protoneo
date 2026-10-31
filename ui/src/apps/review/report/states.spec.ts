import { describe, expect, it } from 'vitest'
import type { ReportState } from '../api'
import { orderReports, reportView } from './states'

const state = (over: Partial<ReportState>): ReportState => ({
  templateId: 'author_report', title: 'Author report', roleReport: false, status: 'not_built', reportId: null, revision: 0, createdAt: null, error: null, sections: [], ...over,
})

describe('report actions on the job page', () => {
  it('puts the role report first', () => {
    const out = orderReports([state({}), state({ templateId: 'reviewer_report', roleReport: true })])
    expect(out.map((r) => r.templateId)).toEqual(['reviewer_report', 'author_report'])
  })

  it('offers build only when the run is done and no build runs', () => {
    expect(reportView(state({}), false, true).action).toBe('build')
    expect(reportView(state({}), true, true).action).toBeNull()
    expect(reportView(state({}), false, false).action).toBeNull()
  })

  it('offers rebuild for a partial report and names what was not written', () => {
    const v = reportView(state({ status: 'partial', sections: [
      { sectionId: 'a', title: 'Strengths', status: 'done' },
      { sectionId: 'b', title: 'Weaknesses', status: 'failed' },
    ] }), false, true)
    expect(v.action).toBe('rebuild')
    expect(v.note).toBe('Not written: Weaknesses.')
  })

  it('offers nothing for a finished report', () => {
    expect(reportView(state({ status: 'completed', revision: 2 }), false, true).action).toBeNull()
  })

  it('says when a report was written instead of its revision number', () => {
    const v = reportView(state({ status: 'completed', revision: 5, createdAt: '2020-01-02T10:00:00Z' }), false, true)
    expect(v.label).toMatch(/^Written /)
    expect(v.label).not.toMatch(/5|Revision/)
    expect(v.title).toBe('Revision 5')
    expect(reportView(state({ status: 'edited', revision: 7 }), false, true).label).toBe('Edited by a person')
  })
})
