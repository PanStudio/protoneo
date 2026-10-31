// What the job page says about each report the program offers and which
// action it offers: build a report nobody asked for yet, rebuild a failed or
// cut-off one, or nothing while a build runs.
import type { ReportState } from '../api'

export interface ReportView {
  state: ReportState
  /** PStatus key: picks the dot's tone. */
  status: string
  label: string
  action: 'build' | 'rebuild' | null
  /** One plain sentence under the report's name. */
  note: string
}

const BUILD_COST = 'Building it runs another writer pass over this record, several minutes on local models.'

/** The role's report first, then the rest in the program's order. */
export function orderReports(reports: readonly ReportState[]): ReportState[] {
  return [...reports.filter((r) => r.roleReport), ...reports.filter((r) => !r.roleReport)]
}

export function failedSections(state: ReportState): string[] {
  return state.sections.filter((s) => s.status === 'failed' || s.status === 'pending' || s.status === 'writing').map((s) => s.title)
}

/** `busy`: a build for this run is running, so the server refuses another (409). */
export function reportView(state: ReportState, busy: boolean, runDone: boolean): ReportView {
  const done = state.sections.filter((s) => s.status === 'done' || s.status === 'edited').length
  const total = state.sections.length
  const idle = runDone && !busy
  switch (state.status) {
    case 'building':
      return { state, status: 'building', label: 'Writing', action: null, note: `${done} of ${total} sections written.` }
    case 'completed':
      return { state, status: 'completed', label: `Revision ${state.revision}`, action: null, note: state.roleReport ? 'The report for your role.' : 'Built on request.' }
    case 'edited':
      return { state, status: 'completed', label: `Edited, revision ${state.revision}`, action: null, note: 'A person edited this report. Edited fields are kept on rebuild.' }
    case 'partial':
    case 'failed': {
      const missing = failedSections(state)
      const what = missing.length ? `Not written: ${missing.join(', ')}.` : (state.error ?? 'The build stopped early.')
      return { state, status: 'failed', label: state.status === 'partial' ? 'Incomplete' : 'Failed', action: idle ? 'rebuild' : null, note: what }
    }
    default:
      if (state.roleReport)
        return { state, status: runDone ? 'queued' : 'pending', label: runDone ? 'Waiting to build' : 'After the deliberation', action: idle ? 'build' : null, note: 'This job builds it when the deliberation ends.' }
      return { state, status: 'pending', label: 'Not built', action: idle ? 'build' : null, note: BUILD_COST }
  }
}
