/** One criterion row of the decision grid. */
export interface GridRow {
  criterionId: string
  title: string
  min: number
  max: number
  labels: readonly string[]
  values: Readonly<Record<string, number | null>>
  decision: { value: number | string | null; label: string | null; method: string; eventId: string | null } | null
  contested: boolean
  edited?: boolean
}
