<script setup lang="ts">
// An empty or failed state in plain words: one sentence of fact (`title`), one
// of reason (default slot), one action (`actions` slot) and an optional
// secondary link (`secondary` slot). No placeholder boxes, no large icons.
import PIcon from './PIcon.vue'

withDefaults(
  defineProps<{
    title: string
    /** Accepted for v1 callers; only the failure state draws a small alert icon. */
    icon?: string
    tone?: 'neutral' | 'bad'
  }>(),
  { icon: undefined, tone: 'neutral' },
)
</script>

<template>
  <div :class="['pn-empty', `tone-${tone}`]" :role="tone === 'bad' ? 'alert' : undefined">
    <p class="title">
      <PIcon v-if="tone === 'bad'" name="alert" :size="16" class="icon" />{{ title }}
    </p>
    <div v-if="$slots.default" class="body"><slot /></div>
    <div v-if="$slots.actions || $slots.secondary" class="actions">
      <slot name="actions" />
      <span v-if="$slots.secondary" class="secondary"><slot name="secondary" /></span>
    </div>
  </div>
</template>

<style scoped>
.pn-empty {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--pn-space-1);
  padding: var(--pn-space-5) 0;
  color: var(--pn-text-muted);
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
  font-weight: 550;
  color: var(--pn-text);
}

.icon {
  flex: none;
  color: var(--pn-danger);
}

.body {
  font-size: var(--pn-text-sm);
  max-width: 64ch;
}

.actions {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-2);
  flex-wrap: wrap;
}

.secondary {
  font-size: var(--pn-text-sm);
}
</style>
