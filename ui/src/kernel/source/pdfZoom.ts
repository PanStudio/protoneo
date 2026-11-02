// Zoom state shared by the PDF pane and the controls in the surface's bar.
// Pages fit the pane width, stopping at 200%, until the user zooms by hand.
import { ref } from 'vue'

const MIN = 0.4
const MAX = 3
const FIT_MAX = 2

export function usePdfZoom() {
  const scale = ref(1)
  const fitted = ref(true)
  let last: { room: number; natural: number } | null = null

  function apply(): void {
    if (!fitted.value || !last || last.room <= 0 || last.natural <= 0) return
    scale.value = Math.max(MIN, Math.min(FIT_MAX, last.room / last.natural))
  }
  return {
    scale,
    fitted,
    /** The pane has `room` pixels for a page `natural` points wide. */
    measure(room: number, natural: number): void {
      last = { room, natural }
      apply()
    },
    step(delta: number): void {
      fitted.value = false
      // Steps land on whole multiples, so a fitted 140% goes to 150%, then 175%.
      const snapped = delta > 0 ? Math.floor(scale.value / delta + 1e-6) * delta + delta : Math.ceil(scale.value / -delta - 1e-6) * -delta + delta
      scale.value = Math.min(MAX, Math.max(MIN, snapped))
    },
    fit(): void {
      fitted.value = true
      apply()
    },
  }
}

export type PdfZoom = ReturnType<typeof usePdfZoom>
