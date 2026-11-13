<script setup lang="ts">
// The head of a settings section: its title, one sentence on what it controls
// for you, a line of state, and the section's actions.
import { computed } from 'vue'
import { SECTION_BY_ID, type SettingsSectionId } from './sections'

const props = defineProps<{ section: SettingsSectionId }>()
const s = computed(() => SECTION_BY_ID[props.section])
</script>

<template>
  <header class="set-head">
    <div class="words">
      <h2 :id="`set-${s.id}-h`">{{ s.title }}</h2>
      <p class="lede">{{ s.lede }}</p>
      <p v-if="$slots.meta" class="meta"><slot name="meta" /></p>
    </div>
    <div v-if="$slots.actions" class="acts"><slot name="actions" /></div>
  </header>
</template>

<style scoped>
.set-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: var(--pn-space-4) var(--pn-space-6);
  padding-bottom: var(--pn-space-5);
  border-bottom: 1px solid var(--pn-border-strong);
}

.words {
  flex: 1 1 360px;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  min-width: 0;
}

h2 {
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-xl);
  letter-spacing: -0.01em;
}

.lede {
  max-width: 62ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
  line-height: 1.5;
  text-wrap: pretty;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-4);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

.acts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}
</style>
