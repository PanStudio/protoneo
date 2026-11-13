<script lang="ts">
export interface ChoiceLeg {
  /** The step's anchor on the page. */
  href: string
  name: string
  lines: string[]
}
</script>

<script setup lang="ts">
// Your choices as a short route beside the steps: a diamond per step of yours,
// filled once set, outlined in ink where you are, dashed for what is ahead.
// The default slot sits above the route (a title field, say).
import POwn from '../../../kernel/ui/POwn.vue'

const props = defineProps<{ legs: readonly ChoiceLeg[]; open: number | null }>()

function step(n: number): string {
  return props.open === null || n < props.open ? 'is-set' : n === props.open ? 'is-open' : 'is-ahead'
}
</script>

<template>
  <POwn by="you" label="Your choices" class="choices">
    <slot />
    <ol class="path">
      <li v-for="(leg, i) in legs" :key="leg.href" :class="step(i + 1)">
        <a :href="leg.href" class="leg"><span class="pip" aria-hidden="true" />{{ leg.name }}</a>
        <p v-for="line in leg.lines" :key="line" class="line">{{ line }}</p>
      </li>
    </ol>
  </POwn>
</template>

<style scoped>
.choices {
  padding: var(--pn-space-4) var(--pn-space-5);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  box-shadow: inset 0 0 0 1px var(--pn-border);
}

.path {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0;
  list-style: none;
}

.path > li {
  position: relative;
  padding: var(--pn-space-1) 0 var(--pn-space-3) 24px;
}

.path > li:not(:last-child)::before {
  content: '';
  position: absolute;
  top: 22px;
  bottom: -2px;
  left: 5px;
  border-left: 1.5px dashed var(--pn-pencil-line);
}

.path > li.is-set:not(:last-child)::before {
  border-left-style: solid;
  border-color: var(--pn-ink-line);
}

.leg {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  margin-left: -24px;
  font-size: var(--pn-text-sm);
  font-weight: 600;
  color: var(--pn-text);
  text-decoration: none;
}

.leg:hover {
  color: var(--pn-ink);
}

.pip {
  flex: none;
  width: 11px;
  height: 11px;
  margin: 0 6px 0 0.5px;
  transform: rotate(45deg);
  border: 1.5px dashed var(--pn-pencil-line);
  border-radius: 2px;
  background: var(--pn-surface);
}

.is-set .pip {
  border: 0;
  background: var(--pn-ink);
}

.is-open .pip {
  border: 1.5px solid var(--pn-ink);
}

.is-open .leg {
  color: var(--pn-ink);
}

.line {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
  overflow-wrap: anywhere;
}

.leg + .line {
  margin-top: 2px;
}
</style>
