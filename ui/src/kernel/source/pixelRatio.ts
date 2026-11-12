// The device pixel ratio as one shared reactive value. It changes when a window
// moves to another screen or the browser zooms, and a page drawn for the old
// ratio then looks soft, so canvases redraw when it moves.
import { readonly, ref, type Ref } from 'vue'

/** Above this ratio a page canvas costs memory without a visible gain. */
export const MAX_RATIO = 2
/** Pixels in one page canvas, at most. A zoomed page on a dense screen draws at a lower ratio instead. */
export const MAX_CANVAS_PIXELS = 2 ** 23

const ratio = ref(typeof window === 'undefined' ? 1 : window.devicePixelRatio || 1)
let watching = false

function watchRatio(): void {
  if (typeof window === 'undefined' || !window.matchMedia) return
  const query = window.matchMedia(`(resolution: ${ratio.value}dppx)`)
  query.addEventListener(
    'change',
    () => {
      ratio.value = window.devicePixelRatio || 1
      watchRatio()
    },
    { once: true },
  )
}

export function usePixelRatio(): Readonly<Ref<number>> {
  if (!watching) {
    watching = true
    watchRatio()
  }
  return readonly(ratio)
}

/** The backing-store ratio for a canvas `width` by `height` CSS pixels on a screen of `device` ratio. */
export function canvasRatio(width: number, height: number, device: number): number {
  const area = Math.max(1, width * height)
  return Math.min(device, MAX_RATIO, Math.sqrt(MAX_CANVAS_PIXELS / area))
}
