<script setup lang="ts">
// A ruled group inside a settings section: a short heading, a line on what it
// is for, then its rows. Groups are separated by hairlines, never boxed.
import { useId } from 'vue'

withDefaults(defineProps<{ title: string; lede?: string | null; count?: number | string | null }>(), {
  lede: null,
  count: null,
})
const id = `set-g-${useId()}`
</script>

<template>
  <section class="set-group" :aria-labelledby="id">
    <header class="g-head">
      <div class="g-words">
        <h3 :id="id">{{ title }}<span v-if="count !== null" class="pn-num count">{{ count }}</span></h3>
        <p v-if="lede" class="g-lede">{{ lede }}</p>
      </div>
      <div v-if="$slots.actions" class="g-acts"><slot name="actions" /></div>
    </header>
    <slot />
  </section>
</template>

<style scoped>
.set-group {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  min-width: 0;
}

.g-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: var(--pn-space-2) var(--pn-space-4);
}

.g-words {
  flex: 1 1 280px;
  min-width: 0;
}

h3 {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.count {
  color: var(--pn-text-faint);
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
}

.g-lede {
  margin-top: 2px;
  max-width: 66ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.g-acts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}

/* Rows under a group are ruled from its first line. */
.set-group > :deep(.pn-rows) {
  border-top: 1px solid var(--pn-border);
}
</style>
