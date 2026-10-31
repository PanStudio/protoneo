// Submissions under a program: upload, follow parsing, read compliance. The
// view the server returns carries compliance only once every source is ready.
import { defineStore } from 'pinia'
import type { components } from '../../../kernel/api/schema'
import { useKernelServices } from '../../../kernel/services'

export type SubmissionView = components['schemas']['SubmissionView']
export type ComplianceResult = components['schemas']['ComplianceResult']
export type CheckResult = components['schemas']['CheckResult']
export type Finding = components['schemas']['Finding']

const POLL_MS = 1000
const POLL_LIMIT = 900

export type IntakeState = { kind: 'parsing'; done: number; total: number } | { kind: 'failed'; titles: string[] } | { kind: 'ready' }

/** Where an upload stands: still parsing, failed on some file, or ready for the panel. */
export function intakeState(view: SubmissionView): IntakeState {
  const failed = view.sources.filter((s) => s.status === 'failed')
  if (failed.length) return { kind: 'failed', titles: failed.map((s) => s.title || s.source_id) }
  const done = view.sources.filter((s) => s.status === 'ready').length
  if (done < view.sources.length || !view.compliance) return { kind: 'parsing', done, total: view.sources.length }
  return { kind: 'ready' }
}

const CHECKS: Record<string, string> = {
  page_limit: 'Page limit',
  anonymity: 'Anonymity',
  references: 'References',
  sections: 'Required sections',
}

export function checkLabel(check: string): string {
  return CHECKS[check] ?? check.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
}

export function failedChecks(result: ComplianceResult | null): CheckResult[] {
  return result?.checks.filter((c) => c.status === 'fail') ?? []
}

export const useIntakeStore = defineStore('app-review-intake', () => {
  const { api } = useKernelServices()

  /** Files in order; the first is the main document. */
  function upload(programId: string, files: File[], title?: string): Promise<SubmissionView> {
    const form = new FormData()
    for (const f of files) form.append('files', f, f.name)
    if (title) form.append('title', title)
    return api.upload('/api/v1/apps/review/programs/{program_id}/submissions', form, { path: { program_id: programId } })
  }

  function get(submissionId: string): Promise<SubmissionView> {
    return api.get('/api/v1/apps/review/submissions/{submission_id}', { path: { submission_id: submissionId } })
  }

  /** Polls until the submission is ready or failed, or `isCancelled` says stop. */
  async function follow(view: SubmissionView, onUpdate: (v: SubmissionView) => void, isCancelled: () => boolean): Promise<SubmissionView> {
    let current = view
    for (let i = 0; i < POLL_LIMIT && intakeState(current).kind === 'parsing' && !isCancelled(); i++) {
      await new Promise<void>((resolve) => setTimeout(resolve, POLL_MS))
      if (isCancelled()) break
      current = await get(current.submission.submission_id)
      onUpdate(current)
    }
    return current
  }

  return { upload, get, follow }
})
