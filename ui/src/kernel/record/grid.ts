/** One criterion row of the decision grid. */
export interface GridRow {
  criterionId: string
  title: string
  min: number
  max: number
  labels: readonly string[]
  /** A boolean criterion carries booleans; every other scale carries numbers. */
  values: Readonly<Record<string, number | boolean | null>>
  decision: { value: number | string | boolean | null; label: string | null; method: string; eventId: string | null } | null
  contested: boolean
  edited?: boolean
}
