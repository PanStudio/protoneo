// The one way a disagreement's size is written. Spread is how far apart the
// seats' positions sit in the scale's own points ("spread 2"), never a share
// of the scale, so a grid row, a crux card and the run console agree.

/** "spread 2" on a numeric scale, "yes/no split" or "split" otherwise; null when fewer than two seats differ. */
export function spreadWords(values: readonly unknown[]): string | null {
  const held = values.filter((v) => v !== null && v !== undefined)
  if (held.length < 2) return null
  const nums = held.filter((v): v is number => typeof v === 'number' && Number.isFinite(v))
  if (nums.length === held.length) return `spread ${Math.round((Math.max(...nums) - Math.min(...nums)) * 100) / 100}`
  if (new Set(held.map(String)).size < 2) return null
  return held.every((v) => typeof v === 'boolean') ? 'yes/no split' : 'split'
}
