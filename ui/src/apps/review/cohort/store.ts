// Batches: list, one batch's progress, its cohort, launch and resume.
import { defineStore } from 'pinia'
import { useKernelServices } from '../../../kernel/services'
import type { PolicyAck } from '../api'
import { toBatch, toCohort, toCriteria, type Batch, type Cohort, type CriterionInfo } from './model'

export interface BatchLaunch {
  programId: string
  role: string
  label: string
  concurrency: number
  policyAck: PolicyAck | null
  /** Each file with its path inside the picked folder. */
  files: { file: File; path: string }[]
}

export const useBatchStore = defineStore('app-review-batches', () => {
  const { api } = useKernelServices()
  const R = '/api/v1/apps/review'

  async function list(): Promise<Batch[]> {
    const body = await api.get(`${R}/batches`)
    return (Array.isArray(body) ? body : []).map(toBatch)
  }

  async function get(batchId: string): Promise<Batch> {
    return toBatch(await api.get(`${R}/batches/{batch_id}`, { path: { batch_id: batchId } }))
  }

  async function cohort(batchId: string, rankBy: string | null): Promise<Cohort> {
    return toCohort(await api.get(`${R}/batches/{batch_id}/cohort`, { path: { batch_id: batchId }, query: rankBy ? { rank_by: rankBy } : {} }))
  }

  function csvUrl(batchId: string, rankBy: string | null): string {
    return api.url(`${R}/batches/{batch_id}/cohort.csv`, { path: { batch_id: batchId }, query: rankBy ? { rank_by: rankBy } : {} })
  }

  async function criteria(programId: string): Promise<CriterionInfo[]> {
    return toCriteria(await api.get(`${R}/programs/{program_id}`, { path: { program_id: programId } }))
  }

  async function launch(input: BatchLaunch): Promise<Batch> {
    const form = new FormData()
    form.append('program_id', input.programId)
    form.append('role', input.role)
    form.append('concurrency', String(input.concurrency))
    if (input.label) form.append('label', input.label)
    if (input.policyAck) form.append('policy_ack', JSON.stringify(input.policyAck))
    // The file name carries the relative path so the server groups packet folders.
    for (const f of input.files) form.append('files', f.file, f.path)
    return toBatch(await api.upload(`${R}/batches`, form))
  }

  async function resume(batchId: string, concurrency: number): Promise<Batch> {
    return toBatch(await api.post(`${R}/batches/{batch_id}/resume`, { path: { batch_id: batchId }, body: { concurrency } }))
  }

  return { list, get, cohort, csvUrl, criteria, launch, resume }
})
