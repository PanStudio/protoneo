// One job's worksheet: load it, change a field, send one back, fill the form.
import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { useKernelServices } from '../../../kernel/services'
import { saveFile } from './saveFile'
import { toVerifyItem, toWorksheet, type Answer, type FormBlock, type Side, type VerifyItem, type Worksheet } from './api'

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

  // Rereads the sheet after a refusal and keeps the refusal on screen.
  async function reread(): Promise<void> {
    try {
      sheet.value = toWorksheet(await api.get(base, { path }))
      arm()
    } catch {
      // The refusal already shown says enough.
    }
  }

  async function setField(fieldId: string, body: { value?: Answer | null; confirmed?: boolean; discard_suggestion?: boolean }): Promise<boolean> {
    // Accepting names the draft on screen, so a draft rewritten since is refused, not frozen.
    const shown = body.confirmed === true ? sheet.value?.fields.find((f) => f.fieldId === fieldId)?.draftSha : null
    try {
      show(await api.put(`${base}/fields/{field_id}`, { path: { ...path, field_id: fieldId }, body: { ...body, discard_suggestion: body.discard_suggestion ?? false, ...(shown ? { draft_sha: shown } : {}) } }))
      return true
    } catch (cause) {
      fail(cause)
      if (cause instanceof ApiError && cause.status === 409) await reread()
      return false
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

  /** Settle an open crux; a side on a split score may set its rating in the same write. */
  async function rule(cruxId: string, body: { side: Side | null; note?: string; value?: Answer | null }): Promise<boolean> {
    try {
      show(await api.put(`${base}/rulings/{crux_id}`, { path: { ...path, crux_id: cruxId }, body: { note: '', ...body } }))
      return true
    } catch (cause) {
      fail(cause)
      return false
    }
  }

  const verifyItems = shallowRef<VerifyItem[] | null>(null)
  const verifyError = ref<string | null>(null)

  async function loadVerify(): Promise<void> {
    try {
      verifyItems.value = ((await api.get(`${base}/verify`, { path })) as unknown[]).map(toVerifyItem)
      verifyError.value = null
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      verifyError.value = cause.detail ?? cause.message
    }
  }

  async function check(itemId: string, done: boolean): Promise<void> {
    try {
      show(await api.put(`${base}/checks/{item_id}`, { path: { ...path, item_id: itemId }, body: { done } }))
    } catch (cause) {
      fail(cause)
    }
  }

  async function approve(): Promise<boolean> {
    saving.value = true
    try {
      show(await api.post(`${base}/approve`, { path }))
      return true
    } catch (cause) {
      fail(cause)
      return false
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

  return { sheet, error, noForm, saving, blocks, revising, verifyItems, verifyError, load, setField, revise, setForm, exportForm, rule, loadVerify, check, approve, documentUrl }
}
