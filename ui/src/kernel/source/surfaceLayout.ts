// Layout steps for a surface, measured on its container rather than the window,
// because the shell's side navigation and any parent chrome take their share first.
import { computed, onBeforeUnmount, onMounted, ref, type Ref } from 'vue'

export type SurfaceLayout = 'wide' | 'medium' | 'stacked' | 'tabs'

export function layoutFor(width: number): SurfaceLayout {
  return width === 0 || width >= 1280 ? 'wide' : width >= 960 ? 'medium' : width >= 640 ? 'stacked' : 'tabs'
}

export function useSurfaceLayout(root: Ref<HTMLElement | null>) {
  const width = ref(0)
  const layout = computed(() => layoutFor(width.value))
  let resize: ResizeObserver | null = null
  onMounted(() => {
    if (!root.value || !('ResizeObserver' in window)) return
    resize = new ResizeObserver((entries) => {
      const next = entries[0]?.contentRect.width ?? 0
      if (next > 0) width.value = next
    })
    resize.observe(root.value)
  })
  onBeforeUnmount(() => resize?.disconnect())
  return { width, layout }
}
