<script setup lang="ts">
import { computed } from 'vue'
import { statusLabel, statusTone } from './status'

const props = defineProps<{ status: string | null | undefined; label?: string }>()
const tone = computed(() => statusTone(props.status))
const text = computed(() => props.label ?? statusLabel(props.status))
</script>

<template>
  <span :class="['pn-status', `tone-${tone}`]">
    <span class="dot" aria-hidden="true" />
    <span>{{ text }}</span>
  </span>
</template>

<style scoped>
.pn-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
  white-space: nowrap;
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--pn-text-faint);
  flex: none;
}

.tone-ok .dot {
  background: var(--pn-ok);
}
.tone-warn {
  color: var(--pn-warn);
}
.tone-warn .dot {
  background: var(--pn-warn);
}
.tone-bad {
  color: var(--pn-danger);
}
.tone-bad .dot {
  background: var(--pn-danger);
}
.tone-live {
  color: var(--pn-accent);
}
.tone-live .dot {
  background: var(--pn-accent);
  box-shadow: 0 0 0 3px var(--pn-accent-soft);
  animation: pulse 1.6s var(--pn-ease) infinite;
}
.tone-muted {
  color: var(--pn-text-muted);
}

@keyframes pulse {
  50% {
    box-shadow: 0 0 0 5px transparent;
  }
}
</style>
