<script setup lang="ts" generic="T">
// Virtualized list and table-body primitive built on @tanstack/vue-virtual.
// Below `virtualizeAbove` items (or when `disabled`), renders every item directly
// so short lists keep natural height and responsive stacked tables stay intact.
import { useEventListener, useMediaQuery } from '@vueuse/core'
import { useVirtualizer } from '@tanstack/vue-virtual'
import { computed, ref } from 'vue'

const props = withDefaults(
  defineProps<{
    items: readonly T[]
    mode?: 'list' | 'table'
    tableClass?: string
    colspan?: number
    estimateSize?: number
    overscan?: number
    maxHeight?: string
    virtualizeAbove?: number
    disabled?: boolean
    keyOf?: (item: T, index: number) => string | number
  }>(),
  {
    mode: 'list',
    tableClass: 'pn-table pn-table--stack',
    colspan: 6,
    estimateSize: 56,
    overscan: 8,
    maxHeight: '74vh',
    virtualizeAbove: 24,
    disabled: false,
    keyOf: undefined,
  },
)

const scroller = ref<HTMLElement | null>(null)
const narrow = useMediaQuery('(max-width: 600px)')
// Paper has no scroll: every row is laid out while printing.
const printing = ref(false)
useEventListener(window, 'beforeprint', () => (printing.value = true))
useEventListener(window, 'afterprint', () => (printing.value = false))
const active = computed(
  () => !printing.value && !props.disabled && !(props.mode === 'table' && narrow.value) && props.items.length > props.virtualizeAbove,
)

const virtualizer = useVirtualizer(
  computed(() => ({
    count: active.value ? props.items.length : 0,
    getScrollElement: () => scroller.value,
    estimateSize: () => props.estimateSize,
    overscan: props.overscan,
  })),
)

const vItems = computed(() => virtualizer.value.getVirtualItems())
const totalSize = computed(() => virtualizer.value.getTotalSize())
const topPad = computed(() => (vItems.value.length > 0 ? vItems.value[0]!.start : 0))
const bottomPad = computed(() =>
  vItems.value.length > 0 ? Math.max(0, totalSize.value - vItems.value[vItems.value.length - 1]!.end) : 0,
)

function measureElement(el: unknown): void {
  if (el instanceof HTMLElement) virtualizer.value.measureElement(el)
}

function itemKey(item: T, index: number): string | number {
  return props.keyOf ? props.keyOf(item, index) : index
}

defineExpose({ scroller, scrollToIndex: (index: number) => virtualizer.value.scrollToIndex(index) })
</script>

<template>
  <template v-if="mode === 'table'">
    <table v-if="!active" :class="tableClass">
      <thead><slot name="head" /></thead>
      <tbody>
        <template v-for="(item, index) in items" :key="itemKey(item, index)">
          <slot :item="item" :index="index" />
        </template>
      </tbody>
    </table>
    <div v-else ref="scroller" class="pn-virtual-scroller" :style="{ maxHeight }">
      <table :class="[tableClass, 'pn-virtual-table']">
        <thead><slot name="head" /></thead>
        <tbody>
          <tr v-if="topPad > 0" aria-hidden="true" class="spacer">
            <td :colspan="colspan" :style="{ height: `${topPad}px` }" />
          </tr>
          <template v-for="row in vItems" :key="itemKey(items[row.index]!, row.index)">
            <slot :item="items[row.index]!" :index="row.index" />
          </template>
          <tr v-if="bottomPad > 0" aria-hidden="true" class="spacer">
            <td :colspan="colspan" :style="{ height: `${bottomPad}px` }" />
          </tr>
        </tbody>
      </table>
    </div>
  </template>
  <div v-else-if="!active" class="pn-virtual-plain">
    <template v-for="(item, index) in items" :key="itemKey(item, index)">
      <slot :item="item" :index="index" />
    </template>
  </div>
  <div v-else ref="scroller" class="pn-virtual-scroller" :style="{ maxHeight }">
    <div class="pn-virtual-inner" :style="{ height: `${totalSize}px` }">
      <div
        v-for="row in vItems"
        :key="itemKey(items[row.index]!, row.index)"
        :ref="measureElement"
        :data-index="row.index"
        class="pn-virtual-row"
        :style="{ transform: `translateY(${row.start}px)` }"
      >
        <slot :item="items[row.index]!" :index="row.index" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.pn-virtual-scroller {
  overflow-y: auto;
  position: relative;
  width: 100%;
}

.pn-virtual-inner {
  position: relative;
  width: 100%;
}

.pn-virtual-row {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
}

.pn-virtual-table :deep(thead th) {
  position: sticky;
  top: 0;
  z-index: 2;
  background: var(--pn-grain) var(--pn-bg);
}

.spacer td {
  padding: 0 !important;
  border: 0 !important;
}
</style>
