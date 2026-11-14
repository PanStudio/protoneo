// Layout steps for a surface, measured on its container rather than the window,
// because the shell's side navigation and any parent chrome take their share first.
import { computed, onBeforeUnmount, onMounted, ref, watch, type Ref } from 'vue'

export type SurfaceLayout = 'wide' | 'medium' | 'stacked' | 'tabs'

export function layoutFor(width: number): SurfaceLayout {
  return width === 0 || width >= 1280 ? 'wide' : width >= 960 ? 'medium' : width >= 640 ? 'stacked' : 'tabs'
}

export function useSurfaceLayout(root: Ref<HTMLElement | null>) {
  const width = ref(0)
  const layout = computed(() => layoutFor(width.value))
  let resize: ResizeObserver | null = null
  onMounted(() => {
    if (!root.value) return
    // Measured before the first paint, so a phone never paints the wide layout
    // and then jumps to its own when the observer first reports.
    const now = root.value.getBoundingClientRect().width
    if (now > 0) width.value = now
    if (!('ResizeObserver' in window)) return
    resize = new ResizeObserver((entries) => {
      const next = entries[0]?.contentRect.width ?? 0
      if (next > 0) width.value = next
    })
    resize.observe(root.value)
  })
  onBeforeUnmount(() => resize?.disconnect())
  return { width, layout }
}

const FOLD_KEY = 'protoneo.reading.contents'
/** Below this width the contents start folded to their edge, so the page has the room. */
export const ROOMY = 1560

function readFold(): boolean | null {
  try {
    const at = localStorage.getItem(FOLD_KEY)
    return at === 'folded' ? true : at === 'open' ? false : null
  } catch {
    return null
  }
}

/**
 * Which panes a surface shows. Wide, the contents stand beside the page or fold
 * to a thumb index at its edge, as the reader last chose; medium keeps the index
 * and opens the contents over the page; a phone shows one pane at a time.
 * Alone, a wider surface shows the page by itself; a phone already shows one
 * pane at a time, so alone it keeps its three and only gains the whole window.
 */
export function useSurfacePanes(root: Ref<HTMLElement | null>, alone: () => boolean) {
  const { width, layout } = useSurfaceLayout(root)
  const chosen = ref(readFold())
  const folded = computed(() => chosen.value ?? width.value < ROOMY)
  const navOpen = ref(false)
  const tab = ref('document')
  const phone = computed(() => layout.value === 'tabs')
  const rail = computed(() => !alone() && ((layout.value === 'wide' && folded.value) || layout.value === 'medium'))
  const showNav = computed(() => (phone.value ? tab.value === 'navigator' : !alone() && (layout.value === 'wide' ? !folded.value : navOpen.value)))
  const showDoc = computed(() => !phone.value || tab.value === 'document')
  const showInspector = computed(() => (phone.value ? tab.value === 'inspector' : !alone()))

  function toggleNav(): void {
    if (layout.value === 'tabs') tab.value = tab.value === 'navigator' ? 'document' : 'navigator'
    else if (layout.value !== 'wide') navOpen.value = !navOpen.value
    else {
      chosen.value = !folded.value
      try {
        localStorage.setItem(FOLD_KEY, chosen.value ? 'folded' : 'open')
      } catch {
        // The choice just lasts for this page view.
      }
    }
  }

  /** After a pick in the contents, a drawer steps back to the page. */
  function settle(): void {
    if (layout.value !== 'wide') navOpen.value = false
  }

  /** On a phone the inspector is a tab; a wrapper that opens something there shows it.
      A link can ask before the surface has measured itself, so the ask waits for the width. */
  let inspectorAsked = false
  function showInspectorTab(): void {
    if (layout.value === 'tabs') tab.value = 'inspector'
    else inspectorAsked = width.value === 0
  }
  /** On a phone the page is a tab too; a key that needs the page brings it back. */
  function showDocTab(): void {
    if (layout.value === 'tabs') tab.value = 'document'
  }
  watch(width, () => {
    if (inspectorAsked && layout.value === 'tabs') tab.value = 'inspector'
    inspectorAsked = false
  })

  return { width, layout, folded, navOpen, tab, rail, showNav, showDoc, showInspector, toggleNav, settle, showInspectorTab, showDocTab }
}
