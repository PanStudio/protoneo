// Human edits of a report (rule 9). A structured path or a section a person
// edited is protected: later builds keep the human value. The server records
// protection; this module tells the UI what is protected and builds the PUT
// body from the fields that actually changed.
import type { Report } from './adapters'

export const SECTION_PREFIX = 'sections.'

export interface ReportEdit {
  structured_updates: Record<string, unknown>
  section_updates: Record<string, string>
}

/** A path is protected when it or an enclosing path was edited by a person. */
export function isProtected(path: string, protectedFields: readonly string[]): boolean {
  return protectedFields.some((p) => path === p || path.startsWith(`${p}.`))
}

/** True when a person edited this path, an enclosing path, or any path inside it. */
export function touchesProtected(path: string, protectedFields: readonly string[]): boolean {
  return protectedFields.some((p) => path === p || path.startsWith(`${p}.`) || p.startsWith(`${path}.`))
}

export function isSectionProtected(sectionId: string, protectedFields: readonly string[]): boolean {
  return protectedFields.includes(SECTION_PREFIX + sectionId)
}

export function getPath(root: unknown, path: string): unknown {
  let node: unknown = root
  for (const key of path.split('.')) {
    if (typeof node !== 'object' || node === null) return undefined
    node = (node as Record<string, unknown>)[key]
  }
  return node
}

function same(a: unknown, b: unknown): boolean {
  return JSON.stringify(a) === JSON.stringify(b)
}

/**
 * The edit to send: only sections whose text changed and structured paths
 * whose value changed. Returns null when nothing changed.
 */
export function buildEdit(
  report: Report,
  sectionDrafts: Readonly<Record<string, string>>,
  structuredDrafts: Readonly<Record<string, unknown>>,
): ReportEdit | null {
  const section_updates: Record<string, string> = {}
  for (const section of report.sections) {
    const draft = sectionDrafts[section.sectionId]
    if (draft !== undefined && draft !== section.bodyMd) section_updates[section.sectionId] = draft
  }
  const structured_updates: Record<string, unknown> = {}
  for (const [path, value] of Object.entries(structuredDrafts)) {
    if (!same(getPath(report.structured, path), value)) structured_updates[path] = value
  }
  if (Object.keys(section_updates).length === 0 && Object.keys(structured_updates).length === 0) return null
  return { structured_updates, section_updates }
}
