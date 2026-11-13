// Where note cards sit in the margin: level with their span when there is
// room, pushed down just enough not to cover the card above.

export interface MarginItem {
  id: string
  top: number
  height: number
}

export function stackCards(items: readonly MarginItem[], gap = 8): Map<string, number> {
  const out = new Map<string, number>()
  let floor = -Infinity
  for (const item of [...items].sort((a, b) => a.top - b.top || a.id.localeCompare(b.id))) {
    const at = Math.max(item.top, floor)
    out.set(item.id, at)
    floor = at + item.height + gap
  }
  return out
}
