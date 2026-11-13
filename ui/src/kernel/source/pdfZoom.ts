// Zoom state shared by the PDF pane and the controls in the surface's bar.
// Pages fit the pane width, stopping at 200%, until the user zooms by hand.
import { ref } from 'vue'

const MIN = 0.4
const MAX = 3
const FIT_MAX = 2
/** Wheel travel, in pixels, for one tenth of zoom: a mouse notch or a short pinch. */
const PINCH = 40

export type ZoomKey = 'zoom-in' | 'zoom-out' | 'fit'

export function usePdfZoom() {
  const scale = ref(1)
  const fitted = ref(true)
  let last: { room: number; natural: number } | null = null
  let travel = 0

  function apply(): void {
    if (!fitted.value || !last || last.room <= 0 || last.natural <= 0) return
    scale.value = Math.max(MIN, Math.min(FIT_MAX, last.room / last.natural))
  }
  function step(delta: number): void {
    fitted.value = false
    // Steps land on whole multiples, so a fitted 140% goes to 150%, then 175%.
    const snapped = delta > 0 ? Math.floor(scale.value / delta + 1e-6) * delta + delta : Math.ceil(scale.value / -delta - 1e-6) * -delta + delta
    scale.value = Math.min(MAX, Math.max(MIN, snapped))
  }
  function fit(): void {
    fitted.value = true
    apply()
  }
  return {
    scale,
    fitted,
    /** The pane has `room` pixels for a page `natural` points wide. */
    measure(room: number, natural: number): void {
      last = { room, natural }
      apply()
    },
    step,
    fit,
    /** The room's keys: + and − step a quarter, 0 fits the page again. */
    key(action: ZoomKey): boolean {
      if (action === 'fit') fit()
      else step(action === 'zoom-in' ? 0.25 : -0.25)
      return true
    },
    /**
     * A pinch on a trackpad, or Ctrl and the wheel, zooms the paper rather than the
     * whole app around it. Travel adds up so a slow pinch still arrives.
     */
    wheel(event: WheelEvent): void {
      if (!event.ctrlKey) return
      event.preventDefault()
      travel += event.deltaY * (event.deltaMode === 1 ? 16 : 1)
      if (Math.abs(travel) < PINCH) return
      step(travel < 0 ? 0.1 : -0.1)
      travel = 0
    },
  }
}

export type PdfZoom = ReturnType<typeof usePdfZoom>
