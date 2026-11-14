<script setup lang="ts">
// A status word with its dot. Machine work (live) is graphite and turns; a step
// waiting on you is ink; outcomes take their meaning colour (spec 09, section 6).
import { computed } from 'vue'
import { statusLabel, statusTone } from './status'

// `wrap` lets a long reason run to a second line instead of clipping in a narrow column.
const props = defineProps<{ status: string | null | undefined; label?: string; wrap?: boolean }>()
const tone = computed(() => statusTone(props.status))
const text = computed(() => props.label ?? statusLabel(props.status))
</script>

<template>
  <span :class="['pn-status', `tone-${tone}`, { wrap }]">
    <span class="dot" aria-hidden="true" />
    <span class="text">{{ text }}</span>
  </span>
</template>

<style scoped>
.pn-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: var(--pn-text-sm);
  font-weight: 500;
  white-space: nowrap;
}

.text {
  overflow: hidden;
  text-overflow: ellipsis;
}

.wrap {
  align-items: flex-start;
  white-space: normal;
}

.wrap .dot {
  margin-top: calc(0.5lh - 3.5px);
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
.tone-you {
  color: var(--pn-ink);
}
.tone-you .dot {
  background: var(--pn-ink);
  box-shadow: 0 0 0 3px var(--pn-ink-soft);
}
/* Live: a graphite ring with one open side, turning. */
.tone-live {
  color: var(--pn-text);
}
.tone-live .dot {
  width: 9px;
  height: 9px;
  border: 1.5px solid var(--pn-graphite);
  border-top-color: transparent;
  background: none;
  animation: turn 1.1s linear infinite;
}
.tone-muted {
  color: var(--pn-text-muted);
}

@keyframes turn {
  to {
    transform: rotate(360deg);
  }
}
</style>
