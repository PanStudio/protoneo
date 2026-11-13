<script setup lang="ts">
// An empty or failed state in plain words: one sentence of fact (`title`), one
// of reason (default slot), one action (`actions` slot) and an optional
// secondary link (`secondary` slot). A neutral state may carry one small icon,
// hung beside its title like a marginal mark; a failure draws the alert. No
// placeholder boxes, no illustrations. A failed read passes `retry`: the
// state offers it, and runs it on its own when the server answers again.
import { ref } from 'vue'
import { useOnReconnect } from '../stores/connection'
import PButton from './PButton.vue'
import PIcon from './PIcon.vue'

const props = withDefaults(
  defineProps<{
    title: string
    /** A registered icon name, drawn on a small tile above a neutral state. */
    icon?: string
    tone?: 'neutral' | 'bad'
    /** Reads again; shown as the action and run when the server returns. */
    retry?: () => unknown
    retryLabel?: string
  }>(),
  { icon: undefined, tone: 'neutral', retry: undefined, retryLabel: 'Try again' },
)

const busy = ref(false)
async function again(): Promise<void> {
  if (busy.value || !props.retry) return
  busy.value = true
  try {
    await props.retry()
  } finally {
    busy.value = false
  }
}
if (props.retry) useOnReconnect(again)
</script>

<template>
  <div :class="['pn-empty', `tone-${tone}`, { marked: icon && tone !== 'bad' }]" :role="tone === 'bad' ? 'alert' : undefined">
    <span v-if="icon && tone !== 'bad'" class="mark" aria-hidden="true"><PIcon :name="icon" :size="18" /></span>
    <p class="title">
      <PIcon v-if="tone === 'bad'" name="alert" :size="16" class="icon" />{{ title }}
    </p>
    <div v-if="$slots.default" class="body"><slot /></div>
    <div v-if="retry || $slots.actions || $slots.secondary" class="actions">
      <PButton v-if="retry" size="sm" icon="refresh" :loading="busy" @click="again">{{ retryLabel }}</PButton>
      <slot name="actions" />
      <span v-if="$slots.secondary" class="secondary"><slot name="secondary" /></span>
    </div>
  </div>
</template>

<style scoped>
.pn-empty {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  row-gap: 6px;
  padding: var(--pn-space-5) 0;
  color: var(--pn-text-muted);
}

/* The icon hangs in its own column, so the title, reason and action share one edge. */
.marked {
  grid-template-columns: 22px minmax(0, 1fr);
  column-gap: var(--pn-space-3);
}

.marked > :not(.mark) {
  grid-column: 2;
}

.mark {
  grid-row: 1;
  padding-top: 0.2em;
  color: var(--pn-text-faint);
  line-height: 1;
}

.tone-bad {
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-3) calc(var(--pn-rule-own) + var(--pn-space-3));
  border-left: var(--pn-rule-own) solid var(--pn-danger);
  border-radius: var(--pn-radius);
  background: var(--pn-danger-soft);
}

.title {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-family: var(--pn-font-display);
  font-size: calc(var(--pn-text-md) * 1.2);
  font-weight: 520;
  line-height: 1.25;
  letter-spacing: -0.008em;
  color: var(--pn-text);
}

.tone-bad .title {
  font-size: calc(var(--pn-text-md) * 1.08);
  font-weight: 560;
}

.icon {
  flex: none;
  color: var(--pn-danger);
}

.body {
  font-size: var(--pn-text-sm);
  line-height: 1.55;
  max-width: 60ch;
}

.actions {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-3);
  flex-wrap: wrap;
}

.secondary {
  font-size: var(--pn-text-sm);
}
</style>
