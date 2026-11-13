<script setup lang="ts">
// An empty or failed state in plain words: one sentence of fact (`title`), one
// of reason (default slot), one action (`actions` slot) and an optional
// secondary link (`secondary` slot). A neutral state may carry one small icon on
// a tile; a failure draws the alert. No placeholder boxes, no illustrations.
import PIcon from './PIcon.vue'

withDefaults(
  defineProps<{
    title: string
    /** A registered icon name, drawn on a small tile above a neutral state. */
    icon?: string
    tone?: 'neutral' | 'bad'
  }>(),
  { icon: undefined, tone: 'neutral' },
)
</script>

<template>
  <div :class="['pn-empty', `tone-${tone}`]" :role="tone === 'bad' ? 'alert' : undefined">
    <span v-if="icon && tone !== 'bad'" class="tile" aria-hidden="true"><PIcon :name="icon" :size="18" /></span>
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

.tile {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  margin-bottom: var(--pn-space-2);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  box-shadow: var(--pn-shadow-control);
  color: var(--pn-text-muted);
}

.title {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-family: var(--pn-font-display);
  font-size: calc(var(--pn-text-md) * 1.08);
  font-weight: 560;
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
