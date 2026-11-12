// The runs whose report this browser has exported. Report files are plain downloads the
// server does not record, so the Export stage reads this list, kept per browser.
import { ref } from 'vue'

const KEY = 'protoneo.review.reportExported'

function read(): string[] {
  try {
    const raw: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(raw) ? raw.filter((v): v is string => typeof v === 'string') : []
  } catch {
    return []
  }
}

const runs = ref<ReadonlySet<string>>(new Set(read()))

export function markReportExported(runId: string): void {
  if (!runId || runs.value.has(runId)) return
  runs.value = new Set([...runs.value, runId])
  try {
    window.localStorage.setItem(KEY, JSON.stringify([...runs.value]))
  } catch {
    // Storage can be unavailable; the stage still reads exported this session.
  }
}

export function reportExported(runId: string): boolean {
  return runs.value.has(runId)
}
