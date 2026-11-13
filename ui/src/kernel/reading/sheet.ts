// On a tablet the page and the side pane share the height, one above the other. There the
// pane is a sheet: folded to its row of views while the reader reads, open once they ask
// for something in it (a view, a mark, a figure, a key) and as they last left it.
import { computed, nextTick, ref, watch, type Ref } from 'vue'
import type { SurfaceLayout } from '../source/surfaceLayout'

const KEY = 'protoneo.reading.sheet'

function chosen(): boolean {
  try {
    return localStorage.getItem(KEY) === 'open'
  } catch {
    return false
  }
}

/** `asked` says whether the page arrived asking for the pane, as a link to a passage or a view does. */
export function useSheet(layout: Ref<SurfaceLayout>, tab: Ref<string>, asked: () => boolean) {
  const open = ref(asked() || chosen())
  const peek = computed(() => layout.value === 'stacked' && !open.value)
  watch(tab, () => void (open.value = true))

  function show(): void {
    open.value = true
  }

  /** The reader's own choice, kept for the next visit. */
  function toggle(): void {
    open.value = !open.value
    try {
      localStorage.setItem(KEY, open.value ? 'open' : 'folded')
    } catch {
      // The choice lasts for this page view.
    }
  }

  /**
   * Escape folds an open sheet away; false where there is none to fold. Focus inside
   * what folds moves to the sheet's handle, so the keyboard is not dropped on the page.
   */
  function fold(body: HTMLElement | null = null): boolean {
    if (layout.value !== 'stacked' || !open.value) return false
    const inside = !!body?.contains(document.activeElement)
    open.value = false
    if (inside) void nextTick(() => body?.parentElement?.querySelector<HTMLElement>('button[aria-expanded]')?.focus())
    return true
  }

  return { open, peek, show, toggle, fold }
}
