// State of one venue form export: the offline file, the chosen block, and the
// server's preview. Answers are the job's worksheet (D-37): each one you give is
// written there, and the file carries only those; the panel's drafts are shown to read.
import { computed, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { useKernelServices } from '../../../kernel/services'
import { blockers, missingFromErrors, rememberForm, toFilled, toPreview, type Answer, type FilledForm, type FormPreview } from './model'

export function useFormExport(jobId: string, programId: string) {
  const { api } = useKernelServices()
  const formText = ref('')
  const fileName = ref('')
  const chosen = ref<string | null>(null)
  /** The panel's drafts seen before the person answered, to offer them back. */
  const machine = reactive<Record<string, { value: Answer; origin: string }>>({})
  const preview = shallowRef<FormPreview | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  // Answers typed but not yet written to the worksheet, by field id.
  const pending = new Map<string, Answer | null>()
  let seq = 0
  let timer: ReturnType<typeof setTimeout> | null = null

  const submission = computed(() => chosen.value ?? preview.value?.submission ?? null)
  const blocked = computed(() => blockers(preview.value, submission.value))

  function body() {
    return { form_text: formText.value, ...(chosen.value ? { submission: chosen.value } : {}) }
  }

  function fail(cause: unknown): void {
    if (!(cause instanceof ApiError)) throw cause
    const errors = Array.isArray(cause.problem.errors) ? cause.problem.errors.map(String) : []
    const named = missingFromErrors(errors)
    error.value = named.length ? `Not yours yet: ${named.join(', ')}` : (cause.detail ?? cause.message)
  }

  async function refresh(): Promise<void> {
    if (!formText.value) return
    const mine = ++seq
    loading.value = true
    try {
      const next = toPreview(await api.post('/api/v1/apps/review/jobs/{job_id}/form/preview', { path: { job_id: jobId }, body: body() }))
      if (mine !== seq) return
      for (const f of next.fields) if (f.draft && f.value !== null && f.origin) machine[f.fieldId] = { value: f.value, origin: f.origin }
      preview.value = next
      error.value = null
    } catch (cause) {
      if (mine === seq) fail(cause)
    } finally {
      if (mine === seq) loading.value = false
    }
  }

  /** Writes the answers given so far to the worksheet; false when one was refused. */
  async function flush(): Promise<boolean> {
    const writes = [...pending.entries()]
    pending.clear()
    try {
      for (const [fieldId, value] of writes) {
        await api.put('/api/v1/apps/review/jobs/{job_id}/worksheet/fields/{field_id}', { path: { job_id: jobId, field_id: fieldId }, body: { value, discard_suggestion: false } })
      }
      return true
    } catch (cause) {
      fail(cause)
      return false
    }
  }

  function later(): void {
    if (timer) clearTimeout(timer)
    timer = setTimeout(() => void flush().then((ok) => (ok ? refresh() : undefined)), 350)
  }

  async function useFile(name: string, text: string): Promise<void> {
    fileName.value = name
    formText.value = text
    chosen.value = null
    preview.value = null
    rememberForm(programId, name, text)
    await refresh()
  }

  function answer(fieldId: string, value: Answer | null): void {
    pending.set(fieldId, value)
    later()
  }

  async function fill(): Promise<FilledForm | null> {
    if (timer) clearTimeout(timer)
    if (!(await flush())) return null
    try {
      return toFilled(await api.post('/api/v1/apps/review/jobs/{job_id}/form', { path: { job_id: jobId }, body: body() }))
    } catch (cause) {
      fail(cause)
      return null
    } finally {
      void refresh()
    }
  }

  watch(chosen, () => void refresh())

  return { formText, fileName, chosen, machine, preview, loading, error, submission, blocked, useFile, answer, fill }
}

/** Saves `text` as a file through the browser's download. */
export function saveText(filename: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
