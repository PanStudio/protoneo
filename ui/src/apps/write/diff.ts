export interface DiffLine {
  text: string
  kind: 'header' | 'hunk' | 'add' | 'remove' | 'context'
}

export interface DiffFile {
  path: string
  lines: DiffLine[]
}

/** Parse the bounded server diff for display without interpreting manuscript text as HTML. */
export function parseDiff(text: string): DiffFile[] {
  const files: DiffFile[] = []
  let current: DiffFile | null = null
  for (const line of text.split('\n')) {
    if (line.startsWith('--- a/')) {
      current = { path: line.slice(6), lines: [] }
      files.push(current)
    }
    if (!current) continue
    const kind: DiffLine['kind'] = line.startsWith('@@') ? 'hunk'
      : line.startsWith('+++') || line.startsWith('---') ? 'header'
        : line.startsWith('+') ? 'add'
          : line.startsWith('-') ? 'remove' : 'context'
    current.lines.push({ text: line, kind })
  }
  return files
}
