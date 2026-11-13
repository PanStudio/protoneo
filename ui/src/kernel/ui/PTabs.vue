<script setup lang="ts">
// Accessible horizontal tablist backed by reka-ui TabsRoot / TabsList / TabsTrigger.
// The root renders as its list, so a class set on PTabs lands on the flex row of
// tabs itself (a caller may wrap it, pad it, or make it sticky).
import { TabsList, TabsRoot, TabsTrigger } from 'reka-ui'
import { nextTick, ref, watch } from 'vue'

export interface TabItem {
  id: string
  label: string
  count?: number | null
  disabled?: boolean
}

defineProps<{ tabs: readonly TabItem[]; label?: string }>()
const model = defineModel<string>({ required: true })
const listEl = ref<{ $el?: HTMLElement } | null>(null)

watch(
  model,
  async () => {
    await nextTick()
    if (typeof document !== 'undefined' && document.fonts?.ready) await document.fonts.ready
    const container = listEl.value?.$el
    const active = container?.querySelector<HTMLElement>('[aria-selected="true"]')
    if (!container || !active) return
    const bounds = container.getBoundingClientRect()
    const tab = active.getBoundingClientRect()
    container.scrollLeft += (tab.left + tab.right - bounds.left - bounds.right) / 2
  },
  { immediate: true, flush: 'post' },
)
</script>

<template>
  <TabsRoot v-model="model" activation-mode="automatic" as-child>
    <TabsList ref="listEl" class="pn-tabs" :aria-label="label">
      <TabsTrigger
        v-for="tab in tabs"
        :key="tab.id"
        :value="tab.id"
        :disabled="tab.disabled"
        :class="['tab', { 'is-active': model === tab.id }]"
        @click="!tab.disabled && (model = tab.id)"
      >
        {{ tab.label }}
        <span v-if="tab.count !== undefined && tab.count !== null" class="count">{{ tab.count }}</span>
      </TabsTrigger>
    </TabsList>
  </TabsRoot>
</template>

<style scoped>
.pn-tabs {
  display: flex;
  gap: var(--pn-space-5);
  overflow-x: auto;
  scrollbar-width: none;
}

.tab {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-1);
  min-height: calc(var(--pn-control-height) + 4px);
  padding: var(--pn-space-2) 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-sm) var(--pn-font);
  white-space: nowrap;
  cursor: pointer;
  box-shadow: inset 0 -2px 0 transparent;
}

.tab:hover:not(:disabled) {
  color: var(--pn-text);
}

.tab:disabled {
  color: var(--pn-text-faint);
  cursor: not-allowed;
}

.tab {
  transition:
    color var(--pn-dur-1) var(--pn-ease),
    box-shadow var(--pn-dur-2) var(--pn-ease);
}

.tab:hover:not(:disabled):not(.is-active) {
  box-shadow: inset 0 -2px 0 var(--pn-border-control);
}

/* The view you chose: press-black words over your ink. */
.tab.is-active,
.tab[data-state='active'] {
  color: var(--pn-text);
  box-shadow: inset 0 -2px 0 var(--pn-ink);
}

.tab.is-active .count,
.tab[data-state='active'] .count {
  background: var(--pn-ink-soft);
  color: var(--pn-ink);
}

.tab:focus-visible {
  outline-offset: -2px;
}

.count {
  min-width: 20px;
  padding: 0 5px;
  border-radius: var(--pn-radius-pill);
  background: var(--pn-surface-muted);
  font-family: var(--pn-font-mono);
  font-size: 12px;
  line-height: 18px;
  text-align: center;
  color: var(--pn-text-muted);
}
</style>
