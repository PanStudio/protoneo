// Shapes of the review app API (/api/v1/apps/review) and the one place that
// maps server bodies onto them.
import type { components } from '../../kernel/api/schema'
import { isPanelist } from '../../kernel/run/display'

/** The analysis of one source: stages, nodes and edges. Its stages drive the intake view. */
export type PaperAnalysis = components['schemas']['PaperAnalysis']
export type AnalysisStage = components['schemas']['AnalysisStage']
export type SourceRow = components['schemas']['SourceOut']
export type SourceStructure = components['schemas']['SourceStructure']
export type GateId = 'assessments' | 'cruxes'

export type JobRole = 'author' | 'advisor' | 'reviewer' | 'organizer' | 'instructor'

export const ROLES: { id: JobRole; label: string; hint: string }[] = [
  { id: 'author', label: 'Author', hint: 'Check your own work before you submit it.' },
  { id: 'advisor', label: 'Advisor', hint: 'Give feedback on a student or colleague draft.' },
  { id: 'reviewer', label: 'Reviewer', hint: 'Prepare a review of a submission assigned to you.' },
  { id: 'organizer', label: 'Organizer', hint: 'Screen submissions for a program you run.' },
  { id: 'instructor', label: 'Instructor', hint: 'Assess coursework.' },
]

export interface ProgramSummary {
  programId: string
  name: string
  kind: string
  criteria: number
  panelists: number
  source: string
  /** The program carries a venue review form the offline export fills. */
  hasForm: boolean
  /** draft programs cannot launch until someone confirms them. */
  status: string
  /** An imported program's form, kept as a source: never a paper to review. */
  formSourceId: string | null
}

export interface Seat {
  roleId: string
  displayRole: string
  capabilities: string[]
  modelKey: string
  route: string
  family: string
  node: string
  thinking: boolean
  locality: string
}

export interface Casting {
  programId: string
  lineup: string
  seats: Seat[]
  panelFamilies: string[]
  minModelFamilies: number
  warnings: string[]
  /** The seats that work once the panel is done and read the submission too: the report
   * writer and, for a reviewer's report, the judge. */
  after: Seat[]
}

export interface ReportRef {
  reportId: string
  templateId: string
  revision: number
  status: string
}

export type ReportProgress = 'not_built' | 'building' | 'completed' | 'partial' | 'edited' | 'failed'
export type SectionProgress = 'pending' | 'writing' | 'done' | 'edited' | 'failed'

/** A finding of the lineup's judge on a report, checked against the review and the paper. */
export interface JudgeNote {
  /** The report section it is about, as the report titles it. */
  section: string
  /** The words of the review it is about; empty for an issue the review missed. */
  excerpt: string
  type: string
  severity: 'major' | 'minor'
  /** The prompt's span label the judge read (s:134), or empty. */
  span: string
  quote: string
  explanation: string
}

/** One report the program offers, built or not, with its section progress. */
export interface ReportState {
  templateId: string
  title: string
  /** The report this job's role reads; it builds when the run completes. */
  roleReport: boolean
  status: ReportProgress
  reportId: string | null
  revision: number
  createdAt: string | null
  error: string | null
  sections: { sectionId: string; title: string; status: SectionProgress }[]
  /** The judge's grounded findings on this revision, when the lineup judges and the audit completed. */
  judged?: JudgeNote[]
}

export interface DecisionBrief {
  criterionId: string
  title: string
  value: number | string | boolean | null
  label: string | null
}

export interface Job {
  jobId: string
  submissionId: string
  programId: string
  role: string
  runId: string
  title: string
  sourceIds: string[]
  createdAt: string | null
  status: string
  runStatus: string
  stopReason: string | null
  runError: string | null
  report: ReportRef | null
  reportError: string | null
  decisions: DecisionBrief[]
  reportTemplate: string | null
  reports: ReportState[]
  /** Set on a k-panel job: the ensemble whose panels it compares. */
  ensembleId: string | null
  /** The reviewer is through: the form exported, or signed with no form to export. */
  reviewDone: boolean
  /** The run's program, as it was launched: its name and whether it has a venue form. */
  programName: string
  hasForm: boolean
  /** The lineup the job's writer, judge and report sections come from. */
  lineup: string | null
  /** False for a job started before jobs kept their lineup: it follows the lineup in use now. */
  lineupPinned: boolean
}

type Json = Record<string, unknown>

function obj(value: unknown): Json {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Json) : {}
}

function str(value: unknown, fallback = ''): string {
  return typeof value === 'string' ? value : fallback
}

function strOrNull(value: unknown): string | null {
  return typeof value === 'string' && value ? value : null
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : []
}

/** Lists come back bare today and as {items} later; accept both. */
export function items<T>(body: unknown, item: (raw: unknown) => T): T[] {
  return (Array.isArray(body) ? body : list(obj(body).items)).map(item)
}

export function toProgram(raw: unknown): ProgramSummary {
  const o = obj(raw)
  return {
    programId: str(o.program_id),
    name: str(o.name, str(o.program_id)),
    kind: str(o.kind),
    criteria: list(o.criteria).length,
    panelists: list(o.panel).filter((r) => isPanelist(list(obj(r).capabilities).map(String))).length,
    source: str(o.source),
    hasForm: !!o.review_form && typeof o.review_form === 'object',
    status: str(o.status, 'confirmed'),
    formSourceId: strOrNull(obj(o.origin).form_source_id),
  }
}

function toSeat(raw: unknown): Seat {
  const s = obj(raw)
  return {
    roleId: str(s.role_id),
    displayRole: str(s.display_role, str(s.role_id)),
    capabilities: list(s.capabilities).map(String),
    modelKey: str(s.model_key),
    route: str(s.route),
    family: str(s.family),
    node: str(s.node),
    thinking: s.thinking === true,
    locality: str(s.locality),
  }
}

export function toCasting(body: unknown): Casting {
  const o = obj(body)
  return {
    programId: str(o.program_id),
    lineup: str(o.lineup),
    seats: list(o.seats).map(toSeat),
    after: list(o.after).map(toSeat),
    panelFamilies: list(o.panel_families).map(String),
    minModelFamilies: typeof o.min_model_families === 'number' ? o.min_model_families : 1,
    warnings: list(o.warnings).map(String),
  }
}

export function toJob(raw: unknown): Job {
  const o = obj(raw)
  const r = o.report ? obj(o.report) : null
  return {
    jobId: str(o.job_id),
    submissionId: str(o.submission_id),
    programId: str(o.program_id),
    role: str(o.role),
    runId: str(o.run_id),
    title: str(o.title, str(o.job_id)),
    sourceIds: list(o.source_ids).map(String),
    createdAt: strOrNull(o.created_at),
    status: str(o.status),
    runStatus: str(o.run_status),
    stopReason: strOrNull(o.stop_reason),
    runError: strOrNull(o.run_error),
    report: r
      ? { reportId: str(r.report_id), templateId: str(r.template_id), revision: typeof r.revision === 'number' ? r.revision : 0, status: str(r.status) }
      : null,
    reportError: strOrNull(o.report_error),
    reportTemplate: strOrNull(o.report_template),
    ensembleId: strOrNull(o.ensemble_id),
    reviewDone: o.review_done === true,
    programName: str(o.program_name),
    hasForm: o.has_form === true,
    lineup: strOrNull(o.lineup),
    lineupPinned: o.lineup_pinned !== false,
    reports: list(o.reports).map(toReportState),
    decisions: list(o.decisions).map((raw) => {
      const d = obj(raw)
      return {
        criterionId: str(d.criterion_id),
        title: str(d.title, str(d.criterion_id)),
        value: typeof d.value === 'number' || typeof d.value === 'string' || typeof d.value === 'boolean' ? d.value : null,
        label: strOrNull(d.label),
      }
    }),
  }
}

function toReportState(raw: unknown): ReportState {
  const o = obj(raw)
  return {
    templateId: str(o.template_id),
    title: str(o.title, str(o.template_id)),
    roleReport: o.role_report === true,
    status: str(o.status, 'not_built') as ReportProgress,
    reportId: strOrNull(o.report_id),
    revision: typeof o.revision === 'number' ? o.revision : 0,
    createdAt: strOrNull(o.created_at),
    error: strOrNull(o.error),
    sections: list(o.sections).map((r) => {
      const x = obj(r)
      return { sectionId: str(x.section_id), title: str(x.title, str(x.section_id)), status: str(x.status, 'pending') as SectionProgress }
    }),
    judged: toJudged(o.judge),
  }
}

// Only a finding the backend could ground (its excerpt is in the review and its
// quote in its span) is worth the reviewer's time.
function toJudged(raw: unknown): JudgeNote[] {
  const j = obj(raw)
  if (j.status !== 'completed') return []
  return list(j.findings).flatMap((r) => {
    const f = obj(r)
    if (f.grounded !== true) return []
    return [{
      section: str(f.section),
      excerpt: str(f.review_excerpt),
      type: str(f.type, 'other'),
      severity: f.severity === 'major' ? 'major' as const : 'minor' as const,
      span: str(f.span),
      quote: str(f.source_quote),
      explanation: str(f.explanation),
    }]
  })
}

