// Submissions under a program: upload, follow parsing, read compliance. The
// view the server returns carries compliance only once every source is ready.
import { defineStore } from 'pinia'
import type { components } from '../../../kernel/api/schema'
import type { AiTextReport } from '../../../kernel/reading/types'
import { useKernelServices } from '../../../kernel/services'
import { parseTrouble } from '../../../kernel/ui/status'
import type { PaperAnalysis, SourceRow, SourceStructure } from '../api'

export type SubmissionView = components['schemas']['SubmissionView']
export type ComplianceResult = components['schemas']['ComplianceResult']
export type CheckResult = components['schemas']['CheckResult']
export type Finding = components['schemas']['Finding']

const POLL_MS = 1000
const POLL_LIMIT = 900

export type IntakeState = { kind: 'parsing'; done: number; total: number } | { kind: 'failed'; files: { title: string; why: string }[] } | { kind: 'ready' }

/** Where an upload stands: still parsing, failed on some file, or ready for the panel. */
export function intakeState(view: SubmissionView): IntakeState {
  const failed = view.sources.filter((s) => s.status === 'failed')
  if (failed.length) return { kind: 'failed', files: failed.map((s) => ({ title: s.title || s.source_id, why: parseTrouble(s.error) })) }
  const done = view.sources.filter((s) => s.status === 'ready').length
  if (done < view.sources.length || !view.compliance) return { kind: 'parsing', done, total: view.sources.length }
  return { kind: 'ready' }
}

const CHECKS: Record<string, string> = {
  page_limit: 'Page limit',
  anonymity: 'Anonymity',
  references: 'References',
  sections: 'Required sections',
  consistency: 'Number consistency',
}

export function checkLabel(check: string): string {
  return CHECKS[check] ?? check.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
}

export function failedChecks(result: ComplianceResult | null): CheckResult[] {
  return result?.checks.filter((c) => c.status === 'fail') ?? []
}

// What the papers' AI-text hints mean for the models on the panel. Local
// models are ProtoNeo's default; any model is the reviewer's call. When the
// authors disclose using an AI vendor, a cloud seat sends the paper where they
// already sent it. The style-pattern signal is not an authorship probability,
// and the hint itself never reaches the panel.
export function aiSeatNote(reports: readonly AiTextReport[], cloudSeats: number): string | null {
  if (!reports.length || cloudSeats === 0) return null
  const seats = cloudSeats === 1 ? 'The cloud seat sends' : `The ${cloudSeats} cloud seats send`
  const vendors = [...new Set(reports.flatMap((r) => r.disclosure.vendors))]
  const disclosed = reports.some((r) => r.disclosure.disclosed && !r.disclosure.denied)
  if (disclosed && vendors.length) return `The authors disclose using ${vendors.join(', ')}. ${seats} the paper to a vendor, consistent with what they already shared.`
  if (disclosed) return `The authors disclose using AI. ${seats} the paper to a vendor; local models stay the default, the choice is yours.`
  const top = Math.max(...reports.map((r) => r.style_likelihood))
  const style = top >= 40 ? ` Style-pattern signal ${top}/100 (not an authorship probability).` : ''
  return `No AI-use statement found. ${seats} the paper to a vendor; local models are the default, the choice is yours.${style}`
}

export type StageStatus = 'pending' | 'running' | 'done' | 'failed' | 'skipped'

export interface IntakeStage {
  id: 'parse' | 'compliance' | 'claims' | 'graph'
  label: string
  status: StageStatus
  detail: string | null
  seconds: number | null
}

/** The analysis can still change on its own, so a launch may want to wait for it. */
export function analysisOpen(analysis: PaperAnalysis | null): boolean {
  return analysis?.status === 'waiting' || analysis?.status === 'running'
}

function parseDetail(source: SourceRow | null): string | null {
  const p = source?.progress
  if (!p) return source?.status === 'failed' ? (source.error ?? null) : null
  const at = Math.min(p.done + 1, p.total)
  if (p.stage === 'figures') return `Describing figure ${at} of ${p.total}`
  if (p.stage === 'equations') return `Reading equation ${at} of ${p.total}`
  return 'Reading the file'
}

function parseStage(source: SourceRow | null): IntakeStage {
  const seconds = source?.meta.parse_seconds
  const status: StageStatus = source?.status === 'ready' ? 'done' : source?.status === 'failed' ? 'failed' : source?.status === 'parsing' ? 'running' : 'pending'
  return { id: 'parse', label: 'Parse', status, detail: parseDetail(source), seconds: status === 'done' && typeof seconds === 'number' ? seconds : null }
}

function complianceStage(view: SubmissionView, source: SourceRow | null): IntakeStage {
  const failed = failedChecks(view.compliance).length
  const detail = failed === 0 ? null : failed === 1 ? '1 check failed' : `${failed} checks failed`
  if (view.compliance) return { id: 'compliance', label: 'Compliance', status: 'done', detail, seconds: null }
  return { id: 'compliance', label: 'Compliance', status: source?.status === 'ready' ? 'running' : 'pending', detail: null, seconds: null }
}

function analysisStage(id: 'claims' | 'graph', label: string, analysis: PaperAnalysis | null): IntakeStage {
  const s = analysis?.stages.find((x) => x.id === id)
  const status = s?.status ?? 'pending'
  // A failed stage's words appear once, in the failure line under the stages.
  return { id, label, status, detail: status === 'skipped' ? (s?.detail ?? null) : null, seconds: s?.seconds ?? null }
}

export function intakeStages(view: SubmissionView, source: SourceRow | null, analysis: PaperAnalysis | null): IntakeStage[] {
  return [parseStage(source), complianceStage(view, source), analysisStage('claims', 'Claims', analysis), analysisStage('graph', 'Graph', analysis)]
}

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`
}

/** One line of what intake found. A figure counts as described only if it was. */
export function intakeCounts(structure: Pick<SourceStructure, 'objects' | 'references'>, analysis: Pick<PaperAnalysis, 'nodes' | 'stages' | 'status'>): string {
  const figures = structure.objects.filter((o) => o.kind === 'figure')
  const described = figures.filter((o) => o.status === 'described').length
  const nodes = (type: string) => analysis.nodes.filter((n) => n.type === type).length
  const built = analysis.status === 'done' && analysis.stages.length > 0 && analysis.stages.every((s) => s.status === 'done')
  return [
    figures.length ? `${described} of ${plural(figures.length, 'figure')} described` : 'No figures',
    plural(structure.objects.filter((o) => o.kind === 'table').length, 'table'),
    referenceCount(structure.references),
    ...(built ? [plural(nodes('claim'), 'claim'), plural(nodes('method'), 'method')] : []),
  ].join(', ')
}

// Most venues' references carry no DOI or link, so a bare one is named as such
// and only a reference with no year, never cited, or unread is one to check.
function referenceCount(refs: Pick<SourceStructure, 'references'>['references']): string {
  const odd = refs.filter((r) => r.flags.some((f) => f !== 'no_identifier')).length
  const bare = refs.filter((r) => r.flags.includes('no_identifier')).length
  const notes = [odd ? `${odd} to check` : '', bare ? `${bare} without a DOI or link` : ''].filter(Boolean)
  return `${plural(refs.length, 'reference')}${notes.length ? ` (${notes.join(', ')})` : ''}`
}

/** The pages compliance counted: the text to its last page, with the references only when the program counts them. */
export function countedPages(result: Pick<ComplianceResult, 'pages' | 'checks'>): string {
  if (result.pages === null) return 'no page count'
  const withRefs = result.checks.some((c) => c.check === 'page_limit' && /\bincluding references\b/.test(c.detail))
  return `${plural(result.pages, 'page')} ${withRefs ? 'with' : 'without'} references`
}

/** Why the analysis failed, in plain words: the stage it stopped at and the cause without its exception name. */
export function analysisFailure(analysis: PaperAnalysis | null, source: SourceRow | null): string | null {
  if (analysis?.status !== 'failed') return null
  // The unread file says why on its own, below the rail; a second alert would only repeat it.
  if (source?.status === 'failed') return null
  const stage = analysis.stages.find((s) => s.status === 'failed')
  const cause = (stage?.detail ?? analysis.error ?? '').replace(/^\w+: (?:[A-Z]\w+: )?/, '')
  const what = stage?.id === 'graph' ? 'The graph could not be built' : 'The claims could not be read'
  return cause ? `${what}: ${cause}` : `${what}.`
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
