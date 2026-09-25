<script setup lang="ts">
export interface TabItem {
  id: string
  label: string
  count?: number | null
  disabled?: boolean
}

defineProps<{ tabs: readonly TabItem[]; label?: string }>()
const model = defineModel<string>({ required: true })

function onKey(event: KeyboardEvent, tabs: readonly TabItem[]): void {
  if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return
  const enabled = tabs.filter((t) => !t.disabled)
  const i = enabled.findIndex((t) => t.id === model.value)
  const next = enabled[(i + (event.key === 'ArrowRight' ? 1 : enabled.length - 1)) % enabled.length]
  if (next) model.value = next.id
}
</script>

<template>
  <div class="pn-tabs" role="tablist" :aria-label="label" @keydown="onKey($event, tabs)">
    <button
      v-for="tab in tabs"
      :key="tab.id"
      type="button"
      role="tab"
      :aria-selected="model === tab.id"
      :tabindex="model === tab.id ? 0 : -1"
      :disabled="tab.disabled"
      :class="['tab', { 'is-active': model === tab.id }]"
      @click="model = tab.id"
    >
      {{ tab.label }}
      <span v-if="tab.count !== undefined && tab.count !== null" class="count">{{ tab.count }}</span>
    </button>
  </div>
</template>

<style scoped>
.pn-tabs {
  display: flex;
  gap: 30px;
  overflow-x: auto;
  scrollbar-width: none;
}

.tab {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 48px;
  padding: 12px 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-md) var(--pn-font);
  cursor: pointer;
  box-shadow: inset 0 -2px 0 transparent;
}

.tab:hover:not(:disabled) {
  color: var(--pn-text);
}

.tab:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.tab.is-active {
  color: var(--pn-text);
  font-weight: 600;
  box-shadow: inset 0 -2px 0 var(--pn-text);
}

.count {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}
</style>
