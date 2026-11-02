// Review app store: programs, casting previews, the policy warning and jobs.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import { useKernelServices } from '../../kernel/services'
import {
  items,
  toCasting,
  toJob,
  toPolicyWarning,
  toProgram,
  type Casting,
  type Job,
  type JobRole,
  type PolicyAck,
  type PolicyWarning,
  type ProgramSummary,
} from './api'

export interface LaunchInput {
  /** Library sources, one review over all of them. Ignored when submissionId is set. */
  sourceIds: string[]
  submissionId?: string
  programId: string
  role: JobRole
  title?: string
  policyAck?: PolicyAck
  /** 1 runs one panel; 2 to 8 run an ensemble of that many varied panels. */
  panels?: number
  /** Seat the user as chair (D-31). An ensemble takes neither this nor gates. */
  chair?: boolean
  gates?: ('assessments' | 'cruxes')[]
}

export const useReviewStore = defineStore('app-review', () => {
  const { api } = useKernelServices()

  const programs = shallowRef<ProgramSummary[]>([])
  const jobs = shallowRef<Job[]>([])
  const warning = shallowRef<PolicyWarning | null>(null)
  const loading = ref(false)
  const error = shallowRef<ApiError | null>(null)

  async function guard<T>(task: () => Promise<T>): Promise<T | null> {
    loading.value = true
    error.value = null
    try {
      return await task()
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      error.value = cause
      return null
    } finally {
      loading.value = false
    }
  }

  async function loadPrograms(): Promise<void> {
    await guard(async () => {
      programs.value = items(await api.get('/api/v1/apps/review/programs'), toProgram)
    })
  }

  async function loadJobs(): Promise<void> {
    await guard(async () => {
      jobs.value = items(await api.get('/api/v1/apps/review/jobs'), toJob)
    })
  }

  function casting(programId: string): Promise<Casting> {
    return api.get('/api/v1/apps/review/programs/{program_id}/casting', { path: { program_id: programId } }).then(toCasting)
  }

  async function policyWarning(): Promise<PolicyWarning> {
    warning.value ??= toPolicyWarning(await api.get('/api/v1/apps/review/policy-warning'))
    return warning.value
  }

  async function launch(input: LaunchInput): Promise<Job> {
    const body = await api.post('/api/v1/apps/review/jobs', {
      body: {
        source_ids: input.submissionId ? [] : input.sourceIds,
        ...(input.submissionId ? { submission_id: input.submissionId } : {}),
        program_id: input.programId,
        role: input.role,
        seed: 0,
        panels: input.panels ?? 1,
        chair: input.chair ?? false,
        gates: input.gates ?? [],
        ...(input.title ? { title: input.title } : {}),
        ...(input.policyAck ? { policy_ack: input.policyAck } : {}),
      },
    })
    const job = toJob(body)
    jobs.value = [job, ...jobs.value.filter((j) => j.jobId !== job.jobId)]
    return job
  }

  async function getJob(jobId: string): Promise<Job> {
    return toJob(await api.get('/api/v1/apps/review/jobs/{job_id}', { path: { job_id: jobId } }))
  }

  /** Builds the role's report, or `templateId`, another report the program lists. */
  async function rebuildReport(jobId: string, templateId?: string): Promise<Job> {
    return toJob(
      await api.post('/api/v1/apps/review/jobs/{job_id}/report', { path: { job_id: jobId }, ...(templateId ? { body: { template_id: templateId } } : {}) }),
    )
  }

  return { programs, jobs, warning, loading, error, loadPrograms, loadJobs, casting, policyWarning, launch, getJob, rebuildReport }
})
