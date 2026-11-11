<script setup lang="ts">
// What the panel still disputes, in one place: the list a chair checks at a gate.
// A disagreement on a passage reveals it; one that lives only in the scores says so.
import { computed } from 'vue'
import type { Roster } from '../../../kernel/run/display'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import { cruxCamps, type FactInputs } from './passage'

const props = defineProps<{ inputs: FactInputs; who: Roster | null }>()
const emit = defineEmits<{ span: [spanId: string] }>()

const items = computed(() => props.inputs.cruxes.map((c) => ({ ...c, camps: cruxCamps(c.criterionId, props.inputs) })))
</script>

<template>
  <div class="list">
    <PEmpty v-if="!items.length" title="No open disagreements" icon="scale">Nothing the panel has said is still in dispute.</PEmpty>
    <article v-for="c in items" :key="c.id" class="crux">
      <p class="text">{{ c.text }}</p>
      <ul v-if="c.camps.length" class="camps">
        <li v-for="camp in c.camps" :key="camp.participantId" class="camp">
          <span :style="{ color: who?.color(camp.participantId) }">{{ who?.short(camp.participantId) ?? camp.participantId }}</span>
          <PScoreCell size="sm" :value="camp.value" :min="camp.min" :max="camp.max" />
        </li>
      </ul>
      <button v-if="c.spanIds.length" type="button" class="go" @click="emit('span', c.spanIds[0]!)">
        {{ c.spanIds.length === 1 ? 'Show the passage' : `Show the first of ${c.spanIds.length} passages` }}
      </button>
      <p v-else class="pn-faint">The panel's scores differ, and no passage is cited for it yet.</p>
    </article>
  </div>
</template>

<style scoped>
.list {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.crux {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--pn-space-2);
  padding-bottom: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.text {
  padding-left: var(--pn-space-3);
  border-left: 2px solid var(--pn-signal);
  color: var(--pn-text);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.camps {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2) var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.camp {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.go {
  min-height: var(--pn-control-height);
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.go:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}
</style>
