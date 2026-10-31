// Scale labels can be whole sentences ("3. MEDIUM: Fits the topic, ...").
// Where space is short, show the head before the first colon and keep the
// whole label for a title attribute or a line of its own.

/** The label with runs of whitespace collapsed. */
export function fullLabel(label: string): string {
  return label.replace(/\s+/g, ' ').trim()
}

/** The head before the first colon when there is one, else the whole label. */
export function shortLabel(label: string): string {
  const full = fullLabel(label)
  const cut = full.indexOf(':')
  const head = cut > 0 ? full.slice(0, cut).trim() : ''
  return head || full
}
