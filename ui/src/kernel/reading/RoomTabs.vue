<script setup lang="ts">
// The inspector's header: one strip of views that sticks to the top of the pane
// while its view scrolls under it. Each view counts what waits in it. When an
// app adds views of its own, the strip takes two rows, aligned in columns and
// each named for whose words it shows: the source's, then the app's machines'.
import { computed } from 'vue'
import PTabs, { type TabItem } from '../ui/PTabs.vue'

const props = defineProps<{
  tabs: readonly TabItem[]
  rows?: readonly [string, string] | null
  /** How many of `tabs` are the room's own, the first row when there are two. */
  own?: number
}>()
const model = defineModel<string>({ required: true })
const ownCount = computed(() => Math.max(1, Math.min(4, props.own ?? 4)))
</script>

<template>
  <div class="room-head">
    <div :class="['grid', { split: rows }]">
      <template v-if="rows">
        <span class="row own" aria-hidden="true"><span class="pn-sign pn-sign--paper" />{{ rows[0] }}</span>
        <span class="row app" aria-hidden="true"><span class="pn-sign pn-sign--pencil" />{{ rows[1] }}</span>
      </template>
      <PTabs v-model="model" :class="['strip', `own-${ownCount}`]" :tabs="tabs" label="Reading views" />
    </div>
  </div>
</template>

<style scoped>
.room-head {
  container: room-head / inline-size;
  position: sticky;
  z-index: 5;
  top: 0;
  padding-inline: var(--pn-space-4);
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-bg);
}

.room-head .strip {
  gap: var(--pn-space-4);
}

/* On a phone the four views stay in sight rather than scroll off the edge. */
@container room-head (max-width: 400px) {
  .room-head .strip {
    gap: var(--pn-space-3);
  }
}

.grid.split {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  grid-template-rows: auto auto;
  column-gap: var(--pn-space-3);
  /* The hairline between the two rows. */
  background: linear-gradient(var(--pn-border), var(--pn-border)) 0 50% / 100% 1px no-repeat;
}

.row {
  grid-column: 1;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-text-faint);
  font: 500 var(--pn-label-size) / 1 var(--pn-font);
}

.row.own {
  grid-row: 1;
}

.row.app {
  grid-row: 2;
}

.split .strip {
  grid-column: 2;
  grid-row: 1 / span 2;
  display: grid;
  grid-template-rows: subgrid;
  grid-auto-columns: max-content;
  justify-content: start;
  column-gap: var(--pn-space-3);
  overflow-x: auto;
}

.split .own-1 :deep(.tab:nth-child(-n + 1)),
.split .own-2 :deep(.tab:nth-child(-n + 2)),
.split .own-3 :deep(.tab:nth-child(-n + 3)),
.split .own-4 :deep(.tab:nth-child(-n + 4)) {
  grid-row: 1;
}

.split .own-1 :deep(.tab:nth-child(n + 2)),
.split .own-2 :deep(.tab:nth-child(n + 3)),
.split .own-3 :deep(.tab:nth-child(n + 4)),
.split .own-4 :deep(.tab:nth-child(n + 5)) {
  grid-row: 2;
}

.split .strip :deep(.tab) {
  min-height: var(--pn-control-height);
  padding-block: var(--pn-space-1);
}

/* One sliding rule cannot cross rows; each chosen view carries its own. */
.split .strip :deep(.ink) {
  display: none;
}

.split .strip :deep(.tab.is-active) {
  box-shadow: inset 0 -2px 0 var(--pn-ink);
}

/* A narrow pane drops the row names; the hairline still parts the rows. */
@container room-head (max-width: 380px) {
  .grid.split {
    grid-template-columns: minmax(0, 1fr);
  }

  .row {
    display: none;
  }

  .split .strip {
    grid-column: 1;
    column-gap: var(--pn-space-3);
  }
}
</style>
