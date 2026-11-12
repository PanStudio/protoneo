<script setup lang="ts">
// The cruxes in one place: what the panel still disputes, then what debate
// settled. A crux on a passage reveals it; one that lives only in the scores says so.
import { computed } from 'vue'
import type { Roster } from '../../../kernel/run/display'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import CruxCard from './CruxCard.vue'
import { cruxView } from './crux'
import type { DeskCrux } from './layers'
import type { FactInputs } from './passage'

const props = defineProps<{ inputs: FactInputs; settled: readonly DeskCrux[]; who: Roster | null; closed: boolean }>()
const emit = defineEmits<{ span: [spanId: string] }>()

const open = computed(() => props.inputs.cruxes.map((c) => ({ crux: c, view: cruxView(c, props.inputs, props.who, props.closed ? 'left' : 'open') })))
const done = computed(() => props.settled.map((c) => ({ crux: c, view: cruxView(c, props.inputs, props.who, 'settled') })))
const summary = computed(() => [`${open.value.length} ${props.closed ? 'left open' : 'open'}`, done.value.length ? `${done.value.length} settled in debate` : null].filter(Boolean).join(' · '))
</script>

<template>
  <div class="deck">
    <PEmpty v-if="!open.length && !done.length" title="No cruxes" tone="neutral">Nothing the panel has said is in dispute.</PEmpty>
    <template v-else>
      <p class="summary pn-num">{{ summary }}</p>
      <CruxCard v-for="(c, i) in open" :key="c.crux.id" :crux="c.crux" :view="c.view" :index="i + 1" :who="who" @span="emit('span', $event)" />
      <CruxCard v-for="(c, i) in done" :key="c.crux.id" :crux="c.crux" :view="c.view" :index="open.length + i + 1" :who="who" @span="emit('span', $event)" />
    </template>
  </div>
</template>

<style scoped>
.deck {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.summary {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}
</style>
