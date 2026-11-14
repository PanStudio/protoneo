import type { SourceInfo } from '../../../kernel/source/adapters'
import type { ProgramSummary } from '../api'

/** Ready sources a panel can review: not a program's imported form, not a human's transcript. */
export function reviewableSources(items: SourceInfo[], programs: ProgramSummary[], filter = ''): SourceInfo[] {
  const forms = new Set(programs.map((p) => p.formSourceId).filter(Boolean))
  const needle = filter.trim().toLowerCase()
  return items.filter(
    (s) => s.status === 'ready' && s.kind !== 'transcript' && !forms.has(s.sourceId) && (!needle || s.title.toLowerCase().includes(needle)),
  )
}
