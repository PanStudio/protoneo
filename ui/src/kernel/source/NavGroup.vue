<script setup lang="ts">
// One collapsible group of the navigator. Inside a navigator its open state is
// the navigator's, remembered per browser; anywhere else it is just local.
import { computed, inject, ref } from 'vue'
import PIcon from '../ui/PIcon.vue'
import { navGroupsKey } from './navigator'

const props = defineProps<{ id: string; label: string; count?: number | null }>()
const groups = inject(navGroupsKey, null)
const local = ref(false)
const closed = computed(() => (groups ? groups.closed.value.has(props.id) : local.value))

function toggle(): void {
  if (groups) groups.toggle(props.id)
  else local.value = !local.value
}
</script>

<template>
  <section class="group" :data-group="id">
    <button type="button" class="head" :aria-expanded="!closed" @click="toggle">
      <PIcon :name="closed ? 'right' : 'down'" :size="14" />
      <span class="pn-label">{{ label }}</span><span v-if="count !== null && count !== undefined" class="count">{{ count }}</span>
    </button>
    <slot v-if="!closed" />
  </section>
</template>

<style scoped>
.group {
  display: flex;
  flex-direction: column;
  border-bottom: 1px solid var(--pn-border);
  padding-bottom: var(--pn-space-1);
}

.head {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 40px;
  padding: 0 var(--pn-space-2);
  border: 0;
  background: none;
  color: var(--pn-text-faint);
  cursor: pointer;
}

.count {
  margin-left: auto;
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
  color: var(--pn-text-faint);
}
</style>

<style>
/* Rows inside any navigator group, shared by the kernel and app groups. */
.pn-nav-none {
  padding: 0 var(--pn-space-2) var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.pn-nav-row {
  display: flex;
  gap: var(--pn-space-2);
  width: 100%;
  min-height: 40px;
  padding: 8px var(--pn-space-2);
  border: 0;
  border-left: 2px solid transparent;
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.35 var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.pn-nav-row:hover {
  background: var(--pn-surface-muted);
}

.pn-nav-row.on {
  border-left-color: var(--pn-accent);
  background: var(--pn-surface-muted);
  font-weight: 600;
}
</style>
