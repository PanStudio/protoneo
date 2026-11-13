<script setup lang="ts">
// What the passage view says with nothing in hand: how to take a passage up,
// and the keys that act on one. The same keys are listed in full under "?".
import { useSourceNoun } from '../record/verify'
import PEmpty from '../ui/PEmpty.vue'

const noun = useSourceNoun()
const HINTS = [
  { key: 'N', does: 'Write a note on it' },
  { key: 'A', does: 'Ask about it' },
  { key: 'D', does: 'Define a selected term' },
  { key: '?', does: 'All reading keys' },
] as const
</script>

<template>
  <div class="hints">
    <PEmpty title="Nothing selected" icon="mark">Select words on the page, or pick a mark, a figure or a reference. The passage and what bears on it show here.</PEmpty>
    <dl class="keys" :aria-label="`Keys for a passage of the ${noun()}`">
      <div v-for="h in HINTS" :key="h.key" class="row">
        <dt><kbd>{{ h.key }}</kbd></dt>
        <dd>{{ h.does }}</dd>
      </div>
    </dl>
  </div>
</template>

<style scoped>
.hints {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-1);
}

.hints :deep(.pn-empty) {
  padding-block: var(--pn-space-3);
}

.keys {
  display: flex;
  flex-direction: column;
  margin: 0;
  border-top: 1px solid var(--pn-border);
}

.row {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  min-height: 36px;
  border-bottom: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

dt {
  flex: none;
  width: 28px;
}

dd {
  margin: 0;
}

@media (pointer: coarse) {
  .keys {
    display: none;
  }
}
</style>
