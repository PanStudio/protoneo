<script setup lang="ts">
// Where a machine's words come from (spec 09, the exchange): who said it, which
// model, whether it ran on this machine, the local network or the cloud, what it
// cost and when.
// Set in pencil, so it never outranks the words or your controls.
import { computed } from 'vue'
import PIcon from './PIcon.vue'

export type Where = 'local' | 'network' | 'cloud'

const props = defineProps<{
  /** The role that wrote it: a seat, a reader, a writer. */
  who?: string | null
  model?: string | null
  where?: Where | null
  /** Already formatted, e.g. "2 turns · 55k tokens". */
  cost?: string | null
  /** Already formatted, e.g. "5 min ago". */
  when?: string | null
}>()

const WHERE: Readonly<Record<Where, { word: string; title: string; icon: string }>> = {
  local: { word: 'This machine', title: 'Ran on this machine', icon: 'server' },
  network: { word: 'Local network', title: 'Ran on another machine on your network', icon: 'network' },
  cloud: { word: 'Cloud', title: 'Ran on a cloud model', icon: 'cloud' },
}
const place = computed(() => (props.where ? WHERE[props.where] : null))
// A model id is long and mostly prefix; the tail names it, the tooltip keeps the rest.
const short = computed(() => props.model?.split('/').pop() ?? null)
</script>

<template>
  <span class="pn-prov">
    <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
    <span class="pn-sr-only">From a machine: </span>
    <span v-if="who" class="who">{{ who }}</span>
    <span v-if="short" class="model" :title="`Model ${model}`"><span class="name">{{ short }}</span></span>
    <span v-if="place" :class="['where', where]" :title="place.title">
      <PIcon :name="place.icon" :size="12" />{{ place.word }}
    </span>
    <span v-if="cost" class="cost">{{ cost }}</span>
    <span v-if="when" class="when">{{ when }}</span>
  </span>
</template>

<style scoped>
/* Each dot hangs in the gap before its item; one that lands at the start of a
   wrapped line falls outside the box and is clipped. */
.pn-prov {
  --sep: calc(var(--pn-space-2) * 2 + 0.4em);
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px var(--pn-space-2);
  min-width: 0;
  overflow: clip;
  font-size: var(--pn-text-xs);
  line-height: 1.4;
  color: var(--pn-text-faint);
}

.who {
  font-weight: 600;
  color: var(--pn-text-muted);
}

.model {
  display: inline-flex;
  min-width: 0;
  font-family: var(--pn-font-mono);
  font-size: 0.92em;
}

.name {
  max-width: 22ch;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.where {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 0 6px;
  border: 1px dashed var(--pn-pencil-line);
  border-radius: var(--pn-radius-sm);
}

.cost,
.when {
  font-variant-numeric: tabular-nums;
}

.who + .model::before,
.model + .cost::before,
.where + .cost::before,
.cost + .when::before,
.where + .when::before,
.model + .when::before,
.who + .when::before {
  content: '·';
  display: inline-block;
  width: var(--sep);
  margin-left: calc(-1 * var(--sep));
  text-align: center;
  color: var(--pn-text-faint);
}

.who:has(+ .model, + .when),
.model:has(+ .cost, + .when),
.where:has(+ .cost, + .when),
.cost:has(+ .when) {
  margin-right: calc(var(--sep) - var(--pn-space-2));
}
</style>
