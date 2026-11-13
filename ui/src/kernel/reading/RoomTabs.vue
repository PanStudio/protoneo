<script setup lang="ts">
// The inspector's views. The room's own three come first; when an app adds its
// own they take a second row, the two rows aligned in columns and each named
// for whose words it shows.
import PTabs, { type TabItem } from '../ui/PTabs.vue'

defineProps<{ tabs: readonly TabItem[]; rows?: readonly [string, string] | null }>()
const model = defineModel<string>({ required: true })
</script>

<template>
  <PTabs
    v-model="model"
    class="room-tabs"
    :class="{ split: rows }"
    :style="rows ? { '--row-own': `'${rows[0]}'`, '--row-app': `'${rows[1]}'` } : undefined"
    :tabs="tabs"
    label="Reading views"
  />
</template>

<style scoped>
.room-tabs {
  position: sticky;
  z-index: 5;
  top: 0;
  gap: var(--pn-space-4);
  padding-inline: var(--pn-space-4);
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-bg);
}

.room-tabs.split {
  display: grid;
  grid-template-columns: repeat(4, max-content) 1fr;
  gap: 0 var(--pn-space-4);
  overflow: visible;
  /* The hairline between the two rows. */
  background: linear-gradient(var(--pn-border), var(--pn-border)) 0 50% / 100% 1px no-repeat var(--pn-bg);
}

.room-tabs.split::before,
.room-tabs.split::after {
  grid-column: 1;
  align-self: center;
  min-width: 44px;
  color: var(--pn-text-faint);
  font: 500 var(--pn-label-size) / 1 var(--pn-font);
  font-stretch: 92%;
}

.room-tabs.split::before {
  content: var(--row-own);
  grid-row: 1;
}

.room-tabs.split::after {
  content: var(--row-app);
  grid-row: 2;
}

.room-tabs.split :deep(.tab:nth-child(-n + 3)) {
  grid-row: 1;
}

.room-tabs.split :deep(.tab:nth-child(n + 4)) {
  grid-row: 2;
}
</style>
