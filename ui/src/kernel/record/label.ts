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

/** The text after the first colon, or '' when the label has none. */
export function labelBody(label: string): string {
  const full = fullLabel(label)
  const cut = full.indexOf(':')
  return cut > 0 ? full.slice(cut + 1).trim() : ''
}

/** The label less a leading "4." when the score cell beside it already shows 4. */
export function besideCell(label: string, value: unknown): string {
  const m = /^(\d+(?:\.\d+)?)\s*[.)]\s+/.exec(label)
  return m && Number(m[1]) === value && label.length > m[0].length ? label.slice(m[0].length) : label
}

/** A label shouted in capitals ("4. WEAK ACCEPT") set in sentence case, since the
 *  brand sets no words in capitals; a label with any lowercase is left alone. */
export function quietCaps(label: string): string {
  if (/\p{Ll}/u.test(label) || !/\p{Lu}{2}/u.test(label)) return label
  const lower = label.toLowerCase()
  const i = lower.search(/\p{L}/u)
  return i < 0 ? lower : lower.slice(0, i) + lower.charAt(i).toUpperCase() + lower.slice(i + 1)
}

/** A decision's words beside its score cell: the head, less the number the cell
 *  shows, in sentence case ("2. BORDERLINE: …" beside a 2 reads "Borderline"). */
export function cellLabel(label: string, value: unknown): string {
  return quietCaps(besideCell(shortLabel(label), value))
}
