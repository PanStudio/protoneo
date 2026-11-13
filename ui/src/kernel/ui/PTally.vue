<script setup lang="ts">
// The state of the desk in a few counts: a big number in the display face, a
// status dot and a short label under it (09-brand, layout). A count that is
// yours is ink; zero goes faint so the eye lands on what has something in it.
// A count with `to` opens its list; `active` marks the one a list is filtered
// to. `null` means not known yet, and says so.
import type { RouteLocationRaw } from 'vue-router'
import type { StatusTone } from './status'

export interface TallyItem {
  id: string
  value: number | null
  label: string
  tone?: StatusTone
  to?: RouteLocationRaw
  hint?: string
  active?: boolean
}

defineProps<{ items: readonly TallyItem[]; label?: string }>()
</script>

<template>
  <ul class="pn-tally" :aria-label="label">
    <li v-for="item in items" :key="item.id" :class="[`tone-${item.tone ?? 'muted'}`, { zero: item.value === 0, unknown: item.value === null, on: item.active }]">
      <component :is="item.to ? 'RouterLink' : 'div'" class="cell" :to="item.to" :title="item.hint" :aria-busy="item.value === null || undefined" :aria-current="item.active ? 'true' : undefined">
        <span class="n">{{ item.value ?? '–' }}</span>
        <span class="l"><span class="dot" aria-hidden="true" />{{ item.label }}</span>
      </component>
    </li>
  </ul>
</template>

<style scoped>
.pn-tally {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr));
  margin: 0;
  padding: 0;
  list-style: none;
  border-block: 1px solid var(--pn-border-strong);
}

li {
  min-width: 0;
}

li + li {
  box-shadow: inset 1px 0 0 var(--pn-border);
}

.cell {
  display: flex;
  flex-direction: column;
  gap: 6px;
  height: 100%;
  padding: calc(var(--pn-row-y) + 2px) var(--pn-space-4) var(--pn-row-y);
  color: var(--pn-text);
  transition: background var(--pn-dur-1) var(--pn-ease);
}

a.cell:hover {
  background: var(--pn-surface);
  text-decoration: none;
}

a.cell:hover .l {
  color: var(--pn-text);
}

.on .cell {
  background: var(--pn-surface);
  box-shadow: inset 0 2px 0 var(--pn-ink);
}

.on .l {
  color: var(--pn-text);
}

.n {
  font: 600 var(--pn-title-size) / 1 var(--pn-font-display);
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.03em;
}

.l {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  font-weight: 500;
  transition: color var(--pn-dur-1) var(--pn-ease);
}

.dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--pn-text-faint);
}

.tone-you .n {
  color: var(--pn-ink);
}

.tone-you .dot {
  background: var(--pn-ink);
  box-shadow: 0 0 0 3px var(--pn-ink-soft);
}

.tone-live .dot {
  background: var(--pn-hatch-fine);
  box-shadow: 0 0 0 1px var(--pn-own-panel);
}

.tone-ok .dot {
  background: var(--pn-ok);
}

.tone-warn .dot {
  background: var(--pn-warn);
}

.tone-bad .dot {
  background: var(--pn-danger);
}

.zero .n,
.unknown .n {
  color: var(--pn-text-faint);
}

.zero .dot {
  background: var(--pn-border-strong);
  box-shadow: none;
}

/* On a phone the counts are a glance, not a block: one strip, so the list starts near the top. */
@media (max-width: 560px) {
  .pn-tally {
    grid-template-columns: none;
    grid-auto-flow: column;
    grid-auto-columns: minmax(0, 1fr);
  }

  .cell {
    position: relative;
    gap: var(--pn-space-1);
    padding: var(--pn-space-3) 6px;
  }

  .n {
    font-size: 1.5rem;
  }

  .l {
    align-items: flex-start;
    gap: 5px;
    font-size: min(var(--pn-text-xs), 11.5px);
    letter-spacing: -0.005em;
    line-height: 1.25;
  }

  /* The tone mark moves to the cell's corner, so a word like "Completed" keeps the whole width. */
  .dot {
    position: absolute;
    top: calc(var(--pn-space-3) + 2px);
    right: 6px;
    width: 6px;
    height: 6px;
  }
}
</style>
