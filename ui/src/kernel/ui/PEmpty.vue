<script setup lang="ts">
import PIcon from './PIcon.vue'

withDefaults(defineProps<{ title: string; icon?: string; tone?: 'neutral' | 'bad' }>(), {
  icon: undefined,
  tone: 'neutral',
})
</script>

<template>
  <div :class="['pn-empty', `tone-${tone}`]" :role="tone === 'bad' ? 'alert' : undefined">
    <PIcon v-if="icon" :name="icon" :size="20" class="icon" />
    <p class="title">{{ title }}</p>
    <div v-if="$slots.default" class="body"><slot /></div>
    <div v-if="$slots.actions" class="actions"><slot name="actions" /></div>
  </div>
</template>

<style scoped>
.pn-empty {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: 28px 24px;
  border: 1px dashed var(--pn-border);
  color: var(--pn-text-muted);
}

.tone-bad {
  border-style: solid;
  border-color: var(--pn-danger);
  background: var(--pn-danger-soft);
}

.icon {
  color: var(--pn-text-faint);
}

.tone-bad .icon,
.tone-bad .title {
  color: var(--pn-danger);
}

.title {
  font-weight: 600;
  color: var(--pn-text);
}

.body {
  font-size: var(--pn-text-sm);
  max-width: 60ch;
}

.actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
}
</style>
