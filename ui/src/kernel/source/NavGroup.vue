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
  min-height: 36px;
  padding: 0 var(--pn-space-3);
  border: 0;
  background: none;
  color: var(--pn-text-faint);
  cursor: pointer;
}

.head:hover {
  color: var(--pn-text);
}

.count {
  margin-left: auto;
  font: 400 12px var(--pn-font-mono);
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
  width: calc(100% - 12px);
  min-height: 32px;
  margin-inline: 6px;
  padding: 6px var(--pn-space-2);
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text-muted);
  font: 400 var(--pn-text-sm) / 1.35 var(--pn-font);
  text-align: left;
  cursor: pointer;
  transition: background var(--pn-dur-1) var(--pn-ease);
}

.pn-nav-row:hover {
  background: var(--pn-surface-muted);
  color: var(--pn-text);
}

.pn-nav-row.on {
  background: var(--pn-surface-muted);
  color: var(--pn-text);
  font-weight: 550;
  box-shadow: inset 2px 0 0 var(--pn-text);
}
</style>
