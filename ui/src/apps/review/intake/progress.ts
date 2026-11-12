import type { Stage } from '../../../kernel/ui/PStageRail.vue'
import type { PaperAnalysis, SourceRow } from '../api'
import type { SubmissionView } from './submissions'

type SourceProgress = Pick<SourceRow, 'progress' | 'status'>

export function readingProgress(source: SourceProgress | null, view: SubmissionView) {
  const progress = source?.progress
  if (source?.status !== 'ready' && progress && progress.total > 0 && progress.stage !== 'parsing') return {
    label: progress.stage === 'figures' ? 'Describing figures' : 'Reading equations',
    done: progress.done, total: progress.total,
  }
  const ready = view.sources.filter((s) => s.status === 'ready').length
  if (view.sources.length > 1) return { label: 'Reading files', done: ready, total: view.sources.length }
  return { label: ready ? 'Checking the paper' : 'Reading the paper', done: null, total: null }
}

export function intakeRail(view: SubmissionView, source: SourceProgress | null, analysis: PaperAnalysis | null): Stage[] {
  const read = view.sources.every((s) => s.status === 'ready') && !!view.compliance
  const failed = view.sources.some((s) => s.status === 'failed') || source?.status === 'failed'
  const progress = readingProgress(source, view)
  const detail = progress.total === null ? progress.label : `${progress.label}, ${progress.done} of ${progress.total}`
  return [
    { id: 'intake', label: 'Intake', owner: 'human', state: 'done', detail: `${view.sources.length} ${view.sources.length === 1 ? 'file' : 'files'} received` },
    { id: 'read', label: 'Read', owner: 'machine', state: failed ? 'failed' : read ? 'done' : 'running', detail: failed ? 'A file could not be read' : read ? 'Files read and compliance checked' : detail },
    { id: 'analysis', label: 'Analysis', owner: 'machine',
      state: analysis?.status === 'done' ? 'done' : analysis?.status === 'failed' ? 'failed' : analysis?.status === 'running' ? 'running' : 'queued',
      detail: analysis?.status === 'done' ? 'Analysis complete' : analysis?.status === 'running' ? 'Reading claims and building the graph' : 'Not started',
    },
  ]
}
