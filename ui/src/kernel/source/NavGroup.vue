<script setup lang="ts">
// One collapsible group of the navigator. Inside a navigator its open state is
// the navigator's, remembered per browser; anywhere else it is just local. A
// group may carry its author's sign: a machine's reading is drawn in pencil.
import { computed, inject, ref } from 'vue'
import PIcon from '../ui/PIcon.vue'
import { navGroupsKey } from './navigator'

const props = defineProps<{ id: string; label: string; count?: number | null; sign?: 'paper' | 'pencil' | 'ink' }>()
const groups = inject(navGroupsKey, null)
const local = ref(false)
const open = computed(() => (groups ? groups.open.value.has(props.id) : local.value))

function toggle(): void {
  if (groups) groups.toggle(props.id)
  else local.value = !local.value
}
</script>

<template>
  <section class="group" :data-group="id">
    <button type="button" class="head" :aria-expanded="open" @click="toggle">
      <PIcon class="chev" :class="{ open }" name="right" :size="12" />
      <span v-if="sign" :class="['pn-sign', `pn-sign--${sign}`]" aria-hidden="true" />
      <span class="pn-label">{{ label }}</span><span v-if="count !== null && count !== undefined" class="count">{{ count }}</span>
    </button>
    <slot v-if="open" />
  </section>
</template>

<style scoped>
.group {
  display: flex;
  flex-direction: column;
  border-bottom: 1px solid var(--pn-border);
}

.group:has(> .head[aria-expanded='true']) {
  padding-bottom: var(--pn-space-2);
}

.head {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 34px;
  padding: 0 var(--pn-space-3) 0 var(--pn-space-2);
  border: 0;
  background: none;
  color: var(--pn-text-faint);
  cursor: pointer;
}

.head:hover {
  color: var(--pn-text);
}

.head:hover .pn-label {
  color: var(--pn-text-muted);
}

.chev {
  flex: none;
  transition: transform var(--pn-dur-2) var(--pn-ease-out);
}

.chev.open {
  transform: rotate(90deg);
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
  color: var(--pn-text);
  box-shadow: inset 2px 0 0 var(--pn-ink);
}

.pn-nav-row.on:not(:hover) {
  background: none;
}
</style>
