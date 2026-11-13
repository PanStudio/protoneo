// One job's worksheet: load it, change a field, send one back, fill the form.
import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { useKernelServices } from '../../../kernel/services'
import { saveFile } from './saveFile'
import { toWorksheet, type Answer, type FormBlock, type Worksheet } from './api'

const REVISE_POLL_MS = 3000

export function useWorksheet(jobId: string) {
  const { api } = useKernelServices()
  const base = '/api/v1/apps/review/jobs/{job_id}/worksheet'
  const path = { job_id: jobId }
  const sheet = shallowRef<Worksheet | null>(null)
  const error = ref<string | null>(null)
  const noForm = ref(false)
  const saving = ref(false)
  // Held apart from the sheet: a reload must not take the picker away.
  const blocks = shallowRef<FormBlock[]>([])
  let timer: ReturnType<typeof setTimeout> | null = null

  const revising = computed(() => !!sheet.value?.fields.some((f) => f.revising))

  function fail(cause: unknown): void {
    if (!(cause instanceof ApiError)) throw cause
    error.value = cause.detail ?? cause.message
  }

  function arm(): void {
    if (timer) clearTimeout(timer)
    timer = revising.value ? setTimeout(() => void load(), REVISE_POLL_MS) : null
  }

  function show(body: unknown): Worksheet {
    const next = toWorksheet(body)
    sheet.value = next
    error.value = null
    arm()
    return next
  }

  async function load(): Promise<void> {
    try {
      show(await api.get(base, { path }))
    } catch (cause) {
      // A program with no review form has no worksheet.
      if (cause instanceof ApiError && cause.status === 409) noForm.value = true
      else fail(cause)
    }
  }

  async function setField(fieldId: string, body: { value?: Answer | null; confirmed?: boolean; discard_suggestion?: boolean }): Promise<void> {
    try {
      show(await api.put(`${base}/fields/{field_id}`, { path: { ...path, field_id: fieldId }, body: { ...body, discard_suggestion: body.discard_suggestion ?? false } }))
    } catch (cause) {
      fail(cause)
    }
  }

  async function revise(fieldId: string, note: string): Promise<boolean> {
    try {
      show(await api.post(`${base}/fields/{field_id}/revise`, { path: { ...path, field_id: fieldId }, body: { note } }))
      return true
    } catch (cause) {
      fail(cause)
      return false
    }
  }

  async function setForm(formText: string, submission: string | null): Promise<void> {
    try {
      blocks.value = show(await api.post(`${base}/form`, { path, body: { form_text: formText, submission } })).blocks
    } catch (cause) {
      fail(cause)
    }
  }

  async function exportForm(): Promise<void> {
    saving.value = true
    try {
      const blob = (await api.post(`${base}/export`, { path })) as unknown as Blob
      saveFile(`${sheet.value?.packetKey ?? 'review'}_offline_review.txt`, blob)
      await load()
    } catch (cause) {
      fail(cause)
    } finally {
      saving.value = false
    }
  }

  // Your answers as a document; the server leaves the panel's drafts out.
  function documentUrl(format: 'markdown' | 'pdf'): string {
    return api.url(`${base}/document`, { path, query: { format } })
  }

  onBeforeUnmount(() => {
    if (timer) clearTimeout(timer)
  })

  return { sheet, error, noForm, saving, blocks, revising, load, setField, revise, setForm, exportForm, documentUrl }
}
